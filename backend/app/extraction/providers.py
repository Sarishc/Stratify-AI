"""Who can be asked for a second reading. Each provider takes the prompt and returns a checked `Answer` with its cost.

`anthropic` uses Claude through the official SDK. `compatible` is any service with an OpenAI-style
`/chat/completions` endpoint that honours a JSON schema, including a model you run on your own machine.
A provider only returns text to be checked: `ai.reconcile` decides what is believed, whoever answered.
"""
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

import anthropic
import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from app.core.config import Settings, get_settings

TIMEOUT = 90.0
MAX_OUTPUT = 8_000  # the answer is about 600 tokens; the rest is room for the model to think
# USD per million tokens, input and output, for models that may answer in place of the configured one after a refusal.
CLAUDE_USD = {"claude-haiku-5-5": (0.1, 0.5), "claude-opus-5-6": (4, 20), "claude-opus-5-5": (4, 20), "claude-opus-5": (5, 25), "claude-opus-4-8": (5, 25),
              "claude-sonnet-5-6": (2, 10), "claude-sonnet-5-5": (2, 10), "claude-sonnet-5": (2, 10)}
KEEPS_30_DAYS = ("claude-opus-5-6", "claude-fable-", "claude-mythos-")  # platform.claude.com, "API and data retention", read 28 December 2026


class Copied(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str | None
    line: int | None


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_type: Literal["invoice", "receipt", "purchase_order", "credit_note", "bank_statement", "financial_report", "other"]
    vendor_name: Copied
    invoice_number: Copied
    issue_date: Copied
    due_date: Copied
    po_number: Copied
    payment_terms: Copied
    currency: Copied
    subtotal: Copied
    discount: Copied
    shipping: Copied
    tax: Copied
    total: Copied


class AIUnavailable(Exception):
    """No usable answer. `cost_usd` is what the attempts still cost."""
    def __init__(self, reason: str, cost_usd: float = 0.0):
        super().__init__(reason)
        self.reason, self.cost_usd = reason, cost_usd


@dataclass(frozen=True)
class Reply:
    answer: Answer
    cost_usd: float
    model: str


@dataclass(frozen=True)
class Provider:
    name: str        # the company or service, as shown to customers before they agree
    model: str
    note: str        # what the operator knows about how long it keeps requests
    ask: Callable[[str, str], Reply]
    usd_per_mtok: tuple[float, float] = (0.0, 0.0)


class Budget(Protocol):
    """Money is set aside before a request is made, so documents read at the same time cannot overspend together."""
    def reserve(self, usd: float) -> bool: ...
    def settle(self, reserved: float, actual: float) -> None: ...


def parsed(text: str | None, cost: float) -> Answer:
    try:
        return Answer.model_validate_json(text or "")
    except ValidationError as exc:
        raise AIUnavailable("invalid_output", cost) from exc


# --- Claude --------------------------------------------------------------------------------------

def _claude(s: Settings) -> Callable[[str, str], Reply]:
    def cost_of(usage, model: str) -> float:
        """With a fallback model there is one entry per model that ran, each at its own price."""
        total = 0.0
        for u in (usage.iterations or [usage]):
            name = getattr(u, "model", None) or model
            into, out = (s.ai_input_usd_per_mtok, s.ai_output_usd_per_mtok) if name == s.ai_model else \
                CLAUDE_USD.get(name, (s.ai_input_usd_per_mtok, s.ai_output_usd_per_mtok))
            total += (u.input_tokens + 1.25 * (u.cache_creation_input_tokens or 0)) * into + u.output_tokens * out
        return total / 1_000_000

    def ask(system: str, text: str) -> Reply:
        # The SDK repeats a request itself when the network, a rate limit or a server error stopped it.
        client = anthropic.Anthropic(api_key=s.anthropic_api_key.get_secret_value(), base_url=s.anthropic_base_url,
                                     timeout=TIMEOUT, max_retries=2)
        try:
            r = client.beta.messages.create(
                model=s.ai_model, max_tokens=MAX_OUTPUT, system=system, messages=[{"role": "user", "content": text}],
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": anthropic.transform_schema(Answer)}},
                **({"fallbacks": [{"model": s.ai_fallback_model}], "betas": ["server-side-fallback-2026-07-01"]} if s.ai_fallback_model else {}))
        except anthropic.RateLimitError as exc:
            raise AIUnavailable("rate_limited") from exc
        except anthropic.APITimeoutError as exc:
            raise AIUnavailable("timeout") from exc
        except anthropic.APIConnectionError as exc:
            raise AIUnavailable("connection") from exc
        except anthropic.APIStatusError as exc:
            raise AIUnavailable(f"status_{exc.status_code}") from exc
        cost = cost_of(r.usage, r.model)
        if r.model not in (s.ai_model, s.ai_fallback_model):  # customers agreed to these and no others
            raise AIUnavailable("unexpected_model", cost)
        if r.stop_reason != "end_turn":  # refusal, max_tokens, schema_enforcement_failed
            raise AIUnavailable(str(r.stop_reason), cost)
        return Reply(parsed("".join(b.text for b in r.content if b.type == "text"), cost), cost, r.model)
    return ask


# --- OpenAI-style endpoints ----------------------------------------------------------------------

def _compatible(s: Settings) -> Callable[[str, str], Reply]:
    schema = {"name": "document_fields", "strict": True, "schema": Answer.model_json_schema()}

    def ask(system: str, text: str) -> Reply:
        key = s.ai_compatible_api_key.get_secret_value() if s.ai_compatible_api_key else None
        body = {"model": s.ai_compatible_model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
                "response_format": {"type": "json_schema", "json_schema": schema}}
        with httpx.Client(timeout=TIMEOUT, follow_redirects=False, trust_env=False,
                          headers={"Authorization": f"Bearer {key}"} if key else {}) as client:
            for attempt in range(3):
                reason, wait = "", 2.0 ** attempt
                try:
                    r = client.post(s.ai_compatible_url.rstrip("/") + "/chat/completions", json=body)
                except httpx.TimeoutException:
                    reason = "timeout"
                except httpx.HTTPError:
                    reason = "connection"
                else:
                    if r.status_code == 200:
                        return finish(r)
                    reason = "rate_limited" if r.status_code == 429 else f"status_{r.status_code}"
                    if r.status_code != 429 and r.status_code < 500:
                        raise AIUnavailable(reason)
                    after = r.headers.get("retry-after", "")
                    wait = min(float(after), 20) if after.isdigit() else wait
                if attempt < 2:
                    time.sleep(wait)
        raise AIUnavailable(reason)

    def finish(r: httpx.Response) -> Reply:
        try:
            data = r.json()
            choice, usage = data["choices"][0], data.get("usage") or {}
            cost = (usage.get("prompt_tokens", 0) * s.ai_compatible_input_usd_per_mtok
                    + usage.get("completion_tokens", 0) * s.ai_compatible_output_usd_per_mtok) / 1_000_000
            message, stop = choice["message"], choice.get("finish_reason")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise AIUnavailable("invalid_output") from exc
        if message.get("refusal"):
            raise AIUnavailable("refusal", cost)
        if stop not in ("stop", None):
            raise AIUnavailable(str(stop), cost)
        return Reply(parsed(message.get("content"), cost), cost, s.ai_compatible_model)
    return ask


# --- choosing ------------------------------------------------------------------------------------

def configured() -> list[Provider]:
    """The providers this installation may use, in the order they are tried."""
    s = get_settings()
    if not s.ai_enabled:
        return []
    out = []
    for kind in s.ai_providers:
        if kind == "anthropic":
            models = [s.ai_model, *([s.ai_fallback_model] if s.ai_fallback_model else [])]
            note = "It keeps requests for 30 days." if any(m.startswith(KEEPS_30_DAYS) for m in models) else "It keeps requests as set out in its own terms."
            dearest = max([(s.ai_input_usd_per_mtok, s.ai_output_usd_per_mtok), *(CLAUDE_USD.get(m, (0, 0)) for m in models[1:])])
            out.append(Provider("Anthropic", ", then ".join(models), note, _claude(s), dearest))
        else:
            out.append(Provider(s.ai_compatible_name, s.ai_compatible_model, s.ai_compatible_note, _compatible(s),
                                (s.ai_compatible_input_usd_per_mtok, s.ai_compatible_output_usd_per_mtok)))
    return out


def recipients() -> str:
    """Who receives document text. Stored with an organization's consent, which covers these and nobody else."""
    return ", ".join(sorted({f"{p.name} ({p.model})" for p in configured()}))[:200]


def worst_cost(provider: Provider, system: str, text: str) -> float:
    """More than a request can cost: two characters a token where four are usual, and the longest answer allowed."""
    into, out = provider.usd_per_mtok
    return ((len(system) + len(text)) / 2 + 3_000) * 1.25 * into / 1e6 + MAX_OUTPUT * out / 1e6


# One answer that does not fit the schema is worth repeating; a refusal or a rejected request is not.
AGAIN = ("invalid_output", "schema_enforcement_failed")


def ask(system: str, text: str, budget: Budget | None = None) -> Reply:
    """Try each provider in order. The cost of failed attempts is carried along, never dropped."""
    spent, reasons = 0.0, []
    for provider in configured():
        for _ in range(2):
            most = worst_cost(provider, system, text)
            if budget and not budget.reserve(most):
                raise AIUnavailable("allowance_used", spent)
            try:
                reply = provider.ask(system, text)
                if budget:
                    budget.settle(most, reply.cost_usd)
                return Reply(reply.answer, reply.cost_usd + spent, reply.model)
            except AIUnavailable as exc:
                spent += exc.cost_usd
                if budget and exc.reason != "timeout":  # after a timeout the provider may still charge, so that stays set aside
                    budget.settle(most, exc.cost_usd)
                reasons.append(exc.reason)
                if exc.reason not in AGAIN:
                    break
    raise AIUnavailable(reasons[-1] if reasons else "not_configured", spent)
