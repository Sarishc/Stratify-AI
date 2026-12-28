"""The parsing rules, the optional AI reader (with the network call replaced), and an accuracy gate."""
import io
from datetime import date
from decimal import Decimal

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.core.config import get_settings
from app.extraction import ai, engine, parse, providers
from evals.benchmark import one, report
from evals.corpus import build
from tests.test_safeguards import HEAD, LINES, SUMS, page, swap


@pytest.mark.parametrize(("text", "mark", "want"), [
    ("$1,234.56", ".", "1234.56"), ("1.234,56 €", ",", "1234.56"), ("1 234,56", ",", "1234.56"), ("(45.00)", ".", "-45.00"),
    ("0.10", ".", "0.10"), ("CHF 1'250.00", ".", "1250.00"), ("no number", ".", None)])
def test_money(text, mark, want):
    found = parse.money(text, mark)
    assert (parse.canonical(found[0][0]) if found else None) == want


@pytest.mark.parametrize(("text", "order", "want"), [
    ("March 3, 2026", None, date(2026, 3, 3)), ("2026-03-04", None, date(2026, 3, 4)), ("25/12/2026", None, date(2026, 12, 25)),
    ("03.04.2026", None, date(2026, 4, 3)), ("31/02/2026", None, None)])
def test_dates(text, order, want):
    found = parse.dates(text, order)
    assert (found[0][0] if found else None) == want


# --- AI reader -----------------------------------------------------------------------------------

def answer(**values) -> ai.Answer:
    blank = {n: ai.Copied(text=None, line=None) for n in ai.Answer.model_fields if n != "document_type"}
    return ai.Answer(document_type="invoice", **(blank | {k: ai.Copied(text=t, line=n) for k, (t, n) in values.items()}))


@pytest.fixture
def read(monkeypatch, invoice):
    """Run the real engine on a real PDF; `reply` receives the numbered text and stands in for the model."""
    def run(reply, seed=1):
        data, truth = invoice(seed)
        monkeypatch.setattr(get_settings(), "ai_when", "always")
        monkeypatch.setattr(providers, "ask", lambda system, text, budget=None: providers.Reply(reply(inside(text)), 0.02, "a-model"))
        return engine.run(data, "application/pdf", (), True), truth
    return run


def inside(prompt: str) -> str:
    assert prompt.startswith("<document>\n") and prompt.endswith("\n</document>")
    return prompt[11:-12]


def line_of(text: str, needle: str) -> int:
    return next(int(ln[1:ln.index("]")]) for ln in text.splitlines() if needle in ln)


def test_agreement_raises_confidence_and_cost_is_recorded(read):
    result, d = read(lambda t: answer(invoice_number=(d_number(t), line_of(t, d_number(t)))))
    assert result.fields["invoice_number"].value == d.number and result.fields["invoice_number"].confidence >= ai.AGREED
    assert result.cost_usd == 0.02 and result.extractor.endswith("+a-model")


def d_number(text: str) -> str:
    return next(w for ln in text.splitlines() for w in ln.split() if w.count("-") and any(c.isdigit() for c in w) and "nvoice" in ln)


def test_invented_value_is_discarded(read):
    result, d = read(lambda t: answer(total=("9,999,999.00", 3), vendor_name=("Totally Invented Ltd", 1)))
    assert Decimal(result.fields["total"].value) == d.total and result.fields["vendor_name"].value == d.vendor
    assert [n.code for n in result.notes].count("ai_value_discarded") == 2


def test_line_number_out_of_range_is_discarded(read):
    result, d = read(lambda t: answer(total=(f"{d_total(t)}", 9999)))
    assert Decimal(result.fields["total"].value) == d.total and any(n.code == "ai_value_discarded" for n in result.notes)


def d_total(text: str) -> str:
    return next(ln for ln in text.splitlines() if "Total" in ln).split()[-1].lstrip("$")


def test_disagreement_goes_to_a_person(read):
    """A real number from the wrong place, as a successful prompt injection would produce."""
    def reply(t):
        n = line_of(t, "Subtotal")
        return answer(total=(t.splitlines()[n - 1].split()[-1], n))
    result, d = read(reply)
    assert Decimal(result.fields["total"].value) == d.total
    assert any(n.code == "readers_disagree" for n in result.notes) and result.fields["total"].confidence <= 0.5
    assert not engine.is_clean(result, 0.8)


@pytest.mark.parametrize("reason", ["timeout", "rate_limited", "refusal", "status_500", "invalid_output"])
def test_outage_falls_back_and_says_so(read, reason):
    def down(_):
        raise ai.AIUnavailable(reason, 0.01)
    result, d = read(down)
    assert Decimal(result.fields["total"].value) == d.total
    assert any(n.code == "ai_unavailable" for n in result.notes) and result.cost_usd == 0.01 and not engine.is_clean(result, 0.8)


def test_document_cannot_close_its_own_tag(read):
    seen = []
    read(lambda t: seen.append(t) or answer())
    assert "<" not in seen[0]


def test_nothing_is_sent_unless_operator_and_organization_agree(owner, invoice, monkeypatch, sql):
    calls = []
    monkeypatch.setattr(get_settings(), "ai_when", "always")
    monkeypatch.setattr(providers, "ask", lambda s, t, b=None: calls.append(t) or providers.Reply(answer(), 0.02, "a-model"))
    owner.add(invoice(1)[0])
    monkeypatch.setattr(get_settings(), "ai_enabled", True)
    owner.add(invoice(2)[0])
    assert calls == []  # operator alone is not enough
    assert owner.call("PATCH", "/organization", json={"ai_processing_enabled": True}).status_code == 200
    owner.add(invoice(3)[0])
    assert len(calls) == 1
    monkeypatch.setattr(get_settings(), "ai_enabled", False)
    owner.add(invoice(4)[0])
    assert len(calls) == 1
    assert Decimal(owner.get("/metrics").json()["ai_cost_usd"]) == Decimal("0.02")


def test_a_new_provider_or_model_needs_consent_again(owner, invoice, monkeypatch):
    calls, s = [], get_settings()
    monkeypatch.setattr(providers, "ask", lambda _, t, b=None: calls.append(t) or providers.Reply(answer(), 0.5, "a-model"))
    for name, value in {"ai_enabled": True, "ai_when": "always", "ai_compatible_name": "Own Model", "ai_compatible_model": "m", "ai_compatible_url": "http://model/v1"}.items():
        monkeypatch.setattr(s, name, value)

    def agree():
        return owner.call("PATCH", "/organization", json={"ai_processing_enabled": True}).json()
    org = agree()
    assert [r["name"] for r in org["ai_recipients"]] == ["Anthropic"] and not org["ai_consent_needed"]
    for seed, (name, value) in enumerate([("ai_providers", ["compatible", "anthropic"]), ("ai_model", "claude-sonnet-5-6"), ("ai_fallback_model", "claude-opus-5-5")], 1):
        monkeypatch.setattr(s, name, value)
        assert owner.get("/organization").json()["ai_consent_needed"], name
        before = len(calls)
        owner.add(invoice(seed)[0])
        assert len(calls) == before, name
        assert not agree()["ai_consent_needed"]
    assert "claude-sonnet-5-6, then claude-opus-5-5" in owner.get("/organization").text
    owner.add(invoice(9)[0])
    assert len(calls) == 1


def test_ai_is_asked_only_when_the_reader_is_unsure(invoice, monkeypatch):
    calls = []
    monkeypatch.setattr(providers, "ask", lambda _, t, b=None: calls.append(t) or providers.Reply(answer(), 0.02, "a-model"))
    data, _ = next(d for d in (invoice(n) for n in range(1, 30)) if engine.is_clean(engine.run(d[0], "application/pdf"), 0.85))
    sure = engine.run(data, "application/pdf", (), True)
    assert calls == [] and sure.cost_usd == 0 and sure.extractor == "rules-2"
    data = page(*swap(HEAD, "Invoice No: HS-20418", "Order No: SO-99120"), *LINES, *SUMS)
    unsure = engine.run(data, "application/pdf", (), True)
    assert len(calls) == 1 and unsure.extractor == "rules-2+a-model"
    assert not engine.is_clean(unsure, 0.85)  # an answer that adds nothing does not make a doubtful document pass


@pytest.fixture(scope="module")
def measured():
    return [one(c) for split in ("dev", "heldout", "blind") for c in build(split, 1, 101)]


@pytest.mark.parametrize(("scanned", "precision", "recall"), [(False, 0.99, 0.98), (True, 0.97, 0.95)])
def test_accuracy_gate(measured, scanned, precision, recall):
    """Thresholds from docs/market-readiness/TESTING_STRATEGY.md, over every layout. Full run: `python -m evals.benchmark`."""
    result = report([r for r in measured if r["scanned"] == scanned])
    assert result["passed_as_clean_but_wrong"] == []  # the one that matters most
    assert result["precision"] >= precision and result["recall"] >= recall, result
    assert result["line_items"]["precision"] >= (0.98 if not scanned else 0.85), result["line_items"]


def test_a_short_invoice_on_a_grainy_page_is_read():
    """Ink covers under 1% of this page. Contrast correction used to remove it and leave only paper grain."""
    page = Image.new("L", (1664, 2347), 228)
    draw = ImageDraw.Draw(page)
    for i, line in enumerate(("Marlowe Finch Ltd", "Invoice number INV-79553", "Invoice date 28 June 2026", "Total EUR 2,276.29")):
        draw.text((140, 140 + i * 60), line, fill=30, font=ImageFont.load_default(34))
    page = Image.blend(page, Image.effect_noise(page.size, 40), 0.18)
    assert sum(page.histogram()[:120]) < 0.01 * page.width * page.height
    out = io.BytesIO()
    page.save(out, "JPEG", quality=80)
    result = engine.run(out.getvalue(), "image/jpeg")
    assert result.fields["invoice_number"].value == "INV-79553" and result.fields["total"].value == "2276.29"
