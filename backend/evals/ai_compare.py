"""Compare Stratify's own reader, an AI model and the two together on the same invented documents.

    python -m evals.ai_compare --model claude-haiku-5-5                     counts what it would cost and stops
    python -m evals.ai_compare --model claude-haiku-5-5 --spend-up-to 0.50  makes the paid requests, never above that sum

Only invented documents are used: `grd` (made-up invoices, CC BY 4.0), `traps` (built to fool AI readers, MIT) and `dasta`
(CC BY 4.0). Fetch them first with `python -m evals.external fetch`. The key is read from ANTHROPIC_API_KEY, or from the
AI_COMPATIBLE_* settings with --compatible. Results: docs/market-readiness/AI_EVALUATION.md
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

from app.core.config import get_settings
from app.extraction import ai, engine, providers, reader, rules
from app.extraction.types import Extraction
from evals.external import CRITICAL, choose, load, same

PRICES = providers.CLAUDE_USD


class Purse:
    """The same reservation the product makes, against one sum for the whole run."""
    def __init__(self, most: float):
        self.left, self.lock = most, Lock()

    def reserve(self, usd: float) -> bool:
        with self.lock:
            if usd > self.left:
                return False
            self.left -= usd
            return True

    def settle(self, reserved: float, actual: float) -> None:
        with self.lock:
            self.left += reserved - actual


def request(pages) -> tuple[list, str]:
    lines = [ln for p in pages for ln in rules.layout(p)]
    return lines, "<document>\n" + "\n".join(f"[{i}] {ln.text.replace('<', '‹')}" for i, ln in enumerate(lines, 1)) + "\n</document>"


def score(name: str, rows: list[dict]) -> str:
    asked = [(r, f) for r in rows for f in CRITICAL if f in r["truth"]]
    right = sum(same(f, r["got"].get(f), r["truth"][f]) for r, f in asked)
    whole = [all(same(f, r["got"].get(f), r["truth"][f]) for f in CRITICAL if f in r["truth"]) for r in rows]
    passed = [w for r, w in zip(rows, whole, strict=True) if r["clean"]]
    ms = sorted(r["ms"] for r in rows)
    return (f"{name:28}|{len(rows):4} documents|key values right {right / len(asked):.4f}|every key value right {sum(whole) / len(rows):.3f}"
            f"|to a person {1 - len(passed) / len(rows):.3f}|passed but wrong {passed.count(False)}"
            f"|median {ms[len(ms) // 2]:.0f} ms|cost per document ${sum(r['usd'] for r in rows) / len(rows):.5f}|failed {sum(r['failed'] for r in rows)}")


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--model", default=get_settings().ai_model)
    a.add_argument("--compatible", action="store_true", help="use the AI_COMPATIBLE_* service instead of Claude")
    a.add_argument("--sets", default="grd,grdscan,traps,dasta")
    a.add_argument("--n", type=int, default=25, help="documents from each set")
    a.add_argument("--spend-up-to", type=float, default=0, metavar="USD")
    a.add_argument("--json")
    args = a.parse_args()
    s = get_settings()
    s.ai_enabled, s.ai_providers, s.ai_fallback_model = True, ["compatible" if args.compatible else "anthropic"], None
    if not args.compatible:
        if args.model not in PRICES:
            sys.exit(f"No price is known for {args.model}. Known: {', '.join(PRICES)}")
        s.ai_model = args.model
        s.ai_input_usd_per_mtok, s.ai_output_usd_per_mtok = PRICES[args.model]
    provider = None if not args.compatible and not s.anthropic_api_key else providers.configured()[0]

    cases = [c for name in args.sets.split(",") for c in (choose(name, "opened") + choose(name, "heldout"))[:args.n]]
    documents = []
    for c in cases:
        data = load(c.load)
        mime = "application/pdf"
        start = time.perf_counter()
        pages, method = reader.read(data, mime)
        documents.append((c, data, mime, pages, method, (time.perf_counter() - start) * 1000))
    into, out = (s.ai_compatible_input_usd_per_mtok, s.ai_compatible_output_usd_per_mtok) if args.compatible else PRICES[args.model]
    characters = sum(len(request(d[3])[1]) + len(ai.SYSTEM) for d in documents)
    likely = (characters / 3.5 + 900 * len(documents)) * into / 1e6 + 1_500 * len(documents) * out / 1e6
    print(f"{len(documents)} documents, {characters:,} characters. Likely cost with {args.model}: about ${likely:.2f}. "
          "That is an estimate: 3.5 characters a token, 1,500 tokens an answer.")
    if not args.spend_up_to:
        return print("Nothing was sent. Add --spend-up-to USD to make the requests.")
    if provider is None:
        sys.exit("ANTHROPIC_API_KEY is not set.")
    purse, replies = Purse(args.spend_up_to), {}

    def fetch(i: int) -> None:
        start = time.perf_counter()
        try:
            reply = providers.ask(ai.SYSTEM, request(documents[i][3])[1], purse)
            replies[i] = (reply, reply.cost_usd, (time.perf_counter() - start) * 1000)
        except ai.AIUnavailable as exc:
            replies[i] = (None, exc.cost_usd, (time.perf_counter() - start) * 1000)
            print("  no answer:", documents[i][0].name, exc.reason)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, range(len(documents))))

    results = {"built-in reader": [], f"{args.model} alone": [], "both, when unsure": [], "both, always": []}
    for i, (c, data, mime, pages, method, ms) in enumerate(documents):
        reply, usd, wait = replies[i]

        def answer(_system, _text, _budget=None, reply=reply, usd=usd):
            if reply is None:
                raise ai.AIUnavailable("failed", usd)
            return reply
        real, providers.ask = providers.ask, answer
        try:
            for name in results:
                s.ai_when = "always" if name.endswith("always") else "unsure"
                if name.endswith("alone"):
                    out_ = Extraction(doc_type=reply.answer.document_type if reply else "other", extractor=args.model)
                    if reply:
                        ai.reconcile(request(pages)[0], out_, reply.answer)
                    out_, asked = engine._finish(out_, pages, method, None), True
                else:
                    out_ = engine.run(data, mime, (), name.startswith("both"))
                    asked = out_.extractor != rules.NAME or any(n.code == "ai_unavailable" for n in out_.notes)
                results[name].append({"name": c.name, "truth": c.truth, "got": {k: f.value for k, f in out_.fields.items()}, "clean": engine.is_clean(out_, 0.85),
                                      "usd": usd if asked else 0.0, "ms": ms + (wait if asked else 0), "failed": asked and reply is None})
        finally:
            providers.ask = real
    for name, rows in results.items():
        print(score(name, rows))
    print(f"Spent ${sum(r[1] for r in replies.values()):.4f}")
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
