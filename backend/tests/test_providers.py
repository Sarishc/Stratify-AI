"""The AI providers against a local server that answers like the real services. Nothing leaves this machine.

This proves what we send and how each kind of answer is handled. It does not prove how a real model reads documents.
"""
import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings, get_settings
from app.extraction import providers
from app.services.ai_budget import Allowance

BLANK = {"text": None, "line": None}
GOOD = json.dumps({n: BLANK for n in providers.Answer.model_fields} | {"document_type": "invoice", "total": {"text": "12.00", "line": 3}})


@pytest.fixture
def server(monkeypatch):
    """`plan` holds the answers still to be given; `seen` the requests received."""
    seen, plan = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append((self.path, dict(self.headers), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            status, body = plan.pop(0)
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Retry-After", "0")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    url, s = f"http://127.0.0.1:{http.server_port}", get_settings()
    for name, value in {"ai_enabled": True, "anthropic_api_key": SecretStr("test"), "anthropic_base_url": url, "ai_compatible_url": f"{url}/v1",
                        "ai_compatible_api_key": SecretStr("other"), "ai_compatible_model": "local", "ai_compatible_name": "Own Model",
                        "ai_compatible_input_usd_per_mtok": 1.0, "ai_compatible_output_usd_per_mtok": 2.0, "ai_fallback_model": None, "ai_when": "always"}.items():
        monkeypatch.setattr(s, name, value)
    monkeypatch.setattr(providers.time, "sleep", lambda _: None)
    yield s, seen, plan
    http.shutdown()


def claude(text=GOOD, stop="end_turn", iterations=None, model="claude-opus-5-6"):
    return 200, {"id": "msg_1", "type": "message", "role": "assistant", "model": model, "stop_reason": stop, "stop_sequence": None,
                 "content": [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": text}],
                 "usage": {"input_tokens": 1000, "output_tokens": 100, "iterations": iterations}}


def other(text=GOOD, stop="stop", **message):
    return 200, {"choices": [{"message": {"content": text, **message}, "finish_reason": stop}], "usage": {"prompt_tokens": 1000, "completion_tokens": 100}}


def reason(call) -> tuple[str, float]:
    with pytest.raises(providers.AIUnavailable) as e:
        call()
    return e.value.reason, round(e.value.cost_usd, 6)


def test_claude_request_and_cost(server):
    _, seen, plan = server
    plan.append(claude())
    reply = providers.ask("rules", "text")
    assert reply.answer.total.text == "12.00" and round(reply.cost_usd, 6) == 0.006
    path, headers, body = seen[0]
    assert path.startswith("/v1/messages") and "anthropic-beta" not in {k.lower() for k in headers}
    assert "fallbacks" not in body and body["model"] == "claude-opus-5-6" and body["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert "tools" not in body


def test_a_fallback_model_is_charged_at_its_own_price(server):
    s, seen, plan = server
    s.ai_fallback_model = "claude-opus-4-8"
    used = {"input_tokens": 1000, "output_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "cache_creation": None}
    plan.append(claude(model="claude-opus-4-8", iterations=[{"type": "message", "model": "claude-opus-5-6", **used, "output_tokens": 0},
                                                            {"type": "fallback_message", "model": "claude-opus-4-8", **used}]))
    reply = providers.ask("", "")
    assert seen[0][2]["fallbacks"] == [{"model": "claude-opus-4-8"}] and seen[0][1]["anthropic-beta"] == "server-side-fallback-2026-07-01"
    assert reply.model == "claude-opus-4-8" and round(reply.cost_usd, 6) == round(0.004 + 0.0075, 6)


@pytest.mark.parametrize(("answers", "want"), [
    ([claude("", "refusal")], ("refusal", 0.006)),
    ([claude("{}", "max_tokens")], ("max_tokens", 0.006)),
    ([claude("{}"), claude('{"total": 1}')], ("invalid_output", 0.012)),
    ([claude("{", "schema_enforcement_failed")] * 2, ("schema_enforcement_failed", 0.012)),
    ([(401, {"type": "error", "error": {"type": "authentication_error", "message": "no"}})], ("status_401", 0)),
    ([(429, {"type": "error", "error": {"type": "rate_limit_error", "message": "slow"}})] * 3, ("rate_limited", 0)),
    ([(529, {"type": "error", "error": {"type": "overloaded_error", "message": "busy"}})] * 3, ("status_529", 0)),
])
def test_claude_failures(server, answers, want):
    _, _, plan = server
    plan.extend(answers)
    assert reason(lambda: providers.ask("", "")) == want
    assert plan == []


def test_an_answer_from_a_model_nobody_agreed_to_is_not_used(server):
    _, _, plan = server
    plan.append(claude(model="claude-opus-4-8"))
    assert reason(lambda: providers.ask("", "")) == ("unexpected_model", 0.0075)  # still paid for, at its own price


def spent(owner) -> float:
    return float(owner.get("/organization").json()["ai_spent_usd"])


def test_the_monthly_limit(server, owner, invoice, sql):
    s, seen, plan = server
    assert owner.call("PATCH", "/organization", json={"ai_processing_enabled": True, "ai_monthly_limit_usd": "25"}).status_code == 422  # above the operator's
    org = owner.call("PATCH", "/organization", json={"ai_processing_enabled": True, "ai_monthly_limit_usd": "1"}).json()
    assert (float(org["ai_limit_usd"]), float(org["ai_ceiling_usd"])) == (1, 20)
    plan.append(claude())
    first = owner.add(invoice(1)[0])
    assert len(seen) == 1 and spent(owner) == 0.006
    assert owner.call("DELETE", f"/documents/{first['id']}").status_code == 204 and spent(owner) == 0.006  # deleting gives nothing back
    sql("UPDATE organizations SET ai_spent_usd = 0.9")  # less is left than one request could cost
    doc = owner.add(invoice(2)[0])
    assert len(seen) == 1 and doc["status"] == "needs_review" and "allowance" in next(i["message"] for i in doc["issues"] if i["code"] == "ai_unavailable")
    sql("UPDATE organizations SET ai_spent_month = ai_spent_month - 40")
    plan.append(claude())
    owner.add(invoice(3)[0])
    assert len(seen) == 2 and spent(owner) == 0.006


def test_documents_read_together_cannot_overspend(owner):
    get_settings().ai_monthly_limit_usd = 1
    allowed = []
    threads = [threading.Thread(target=lambda: allowed.append(Allowance(uuid.UUID(owner.org)).reserve(0.17))) for _ in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert allowed.count(True) == 5 and spent(owner) == 0.85


def test_after_a_failure_the_document_can_be_read_again(server, owner, invoice):
    _, _, plan = server
    owner.call("PATCH", "/organization", json={"ai_processing_enabled": True})
    plan.append((400, {"type": "error", "error": {"type": "invalid_request_error", "message": "data retention"}}))
    doc = owner.add(invoice(1)[0])
    assert doc["status"] == "needs_review" and "Read again" in next(i["message"] for i in doc["issues"] if i["code"] == "ai_unavailable")
    assert spent(owner) == 0
    plan.append(claude(json.dumps({n: BLANK for n in providers.Answer.model_fields} | {"document_type": "invoice"})))
    assert owner.post(f"/documents/{doc['id']}/retry").status_code == 202
    again = owner.get(f"/documents/{doc['id']}").json()
    assert "ai_unavailable" not in {i["code"] for i in again["issues"]} and float(again["ai_cost_usd"]) == 0.006


def test_an_answer_off_the_schema_is_asked_for_once_more(server):
    _, _, plan = server
    plan.extend([claude("not json"), claude()])
    assert round(providers.ask("", "").cost_usd, 6) == 0.012


def test_compatible_request_retry_and_cost(server):
    s, seen, plan = server
    s.ai_providers = ["compatible"]
    plan.extend([(503, {}), (429, {}), other()])
    reply = providers.ask("rules", "text")
    assert reply.model == "local" and round(reply.cost_usd, 6) == 0.0012 and len(seen) == 3
    path, headers, body = seen[-1]
    assert path == "/v1/chat/completions" and headers["Authorization"] == "Bearer other"
    assert body["response_format"]["json_schema"]["strict"] and body["messages"][0] == {"role": "system", "content": "rules"}


@pytest.mark.parametrize(("answers", "want"), [
    ([other(refusal="no")], ("refusal", 0.0012)), ([other("{", "length")], ("length", 0.0012)), ([(400, {})], ("status_400", 0)),
    ([(200, {"unexpected": 1})] * 2, ("invalid_output", 0)), ([(200, [])] * 2, ("invalid_output", 0)), ([other("nope")] * 2, ("invalid_output", 0.0024)),
])
def test_compatible_failures(server, answers, want):
    s, _, plan = server
    s.ai_providers = ["compatible"]
    plan.extend(answers)
    assert reason(lambda: providers.ask("", "")) == want
    assert plan == []


def test_the_next_provider_is_asked_and_the_first_one_still_costs(server):
    s, seen, plan = server
    s.ai_providers = ["anthropic", "compatible"]
    plan.extend([claude("", "refusal"), other()])
    reply = providers.ask("", "")
    assert reply.model == "local" and round(reply.cost_usd, 6) == 0.0072 and len(seen) == 2


def test_an_unreachable_provider(server):
    s, _, _ = server
    s.ai_providers, s.ai_compatible_url = ["compatible"], "http://127.0.0.1:9/v1"
    assert reason(lambda: providers.ask("", "")) == ("connection", 0)


@pytest.mark.parametrize("changes", [
    {"ai_providers": ""}, {"ai_providers": "anthropic"}, {"ai_providers": "compatible"}, {"ai_providers": "somebody"},
    {"ai_providers": "compatible", "ai_compatible_model": "m", "ai_compatible_name": "n", "ai_compatible_url": "http://models.example.com/v1"}])
def test_incomplete_settings_stop_the_start(changes):
    base = {"database_url": "x", "redis_url": "x", "encryption_key": get_settings().encryption_key, "ai_enabled": True, "_env_file": None}
    with pytest.raises(ValidationError):
        Settings(**base, **changes)
    Settings(**base, ai_providers="compatible", ai_compatible_model="m", ai_compatible_name="n", ai_compatible_url="http://ollama:11434/v1")
