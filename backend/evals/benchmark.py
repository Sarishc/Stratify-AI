"""Measure extraction against known answers.  python -m evals.benchmark --split heldout --n 20"""
import argparse
import json
import re
import statistics
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal

from app.extraction import engine
from app.extraction.validate import REQUIRED
from evals.corpus import build

THRESHOLD = 0.85


def same(name: str, got: str | None, want: str | None) -> bool:
    if got is None or want is None:
        return got is want
    if name in ("vendor_name", "payment_terms"):
        return re.sub(r"[^a-z0-9]", "", got.lower()) == re.sub(r"[^a-z0-9]", "", want.lower())
    return got == want


def one(case):
    name, mime, data, doc, scanned = case
    start = time.perf_counter()
    out = engine.run(data, mime)
    ms = (time.perf_counter() - start) * 1000
    truth = doc.truth()
    fields = {k: (out.fields[k].value if k in out.fields else None, out.fields[k].confidence if k in out.fields else None, v)
              for k, v in truth.items()}
    want = [(q, a) for _, q, _, a in doc.items]
    got = [(Decimal(i.quantity) if i.quantity else Decimal(1), Decimal(i.amount)) for i in out.items if i.amount]
    lines = sum(1 for w in want if w in got)
    critical = all(same(f, fields[f][0], fields[f][2]) for f in REQUIRED[doc.kind])
    auto = engine.is_clean(out, THRESHOLD)
    return dict(name=name, scanned=scanned, type_ok=out.doc_type == doc.kind, fields=fields, ms=ms, critical=critical, clean=auto,
                lines=(lines, len(want), len(got)))


def report(rows: list[dict]) -> dict:
    out: dict = {"documents": len(rows)}
    per = defaultdict(lambda: [0, 0, 0])  # correct, returned, expected
    for r in rows:
        for f, (got, _, want) in r["fields"].items():
            per[f][0] += got is not None and same(f, got, want)
            per[f][1] += got is not None
            per[f][2] += want is not None
    out["fields"] = {f: {"precision": round(c / max(1, g), 3), "recall": round(c / max(1, w), 3), "n": w} for f, (c, g, w) in per.items()}
    c, g, w = (sum(v[i] for v in per.values()) for i in range(3))
    out["precision"], out["recall"] = round(c / g, 4), round(c / w, 4)
    out["type_accuracy"] = round(sum(r["type_ok"] for r in rows) / len(rows), 4)
    out["critical_fields_all_correct"] = round(sum(r["critical"] for r in rows) / len(rows), 4)
    lc, lw, lg = (sum(r["lines"][i] for r in rows) for i in range(3))
    out["line_items"] = {"precision": round(lc / max(1, lg), 3), "recall": round(lc / lw, 3), "n": lw}
    clean = [r for r in rows if r["clean"]]
    out["sent_to_review"] = round(1 - len(clean) / len(rows), 4)
    out["passed_as_clean_but_wrong"] = [r["name"] for r in clean if not r["critical"]]
    ms = sorted(r["ms"] for r in rows)
    out["latency_ms"] = {"median": round(statistics.median(ms)), "p95": round(ms[int(len(ms) * 0.95) - 1])}
    return out


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--split", choices=["dev", "heldout", "blind"], default="blind")
    a.add_argument("--n", type=int, default=20, help="documents per layout")
    a.add_argument("--seed", type=int, default=7)
    a.add_argument("--workers", type=int, default=6)
    a.add_argument("--errors", action="store_true")
    a.add_argument("--json")
    args = a.parse_args()
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(one, build(args.split, args.n, args.seed)))
    result = {"split": args.split, "seed": args.seed, "digital": report([r for r in rows if not r["scanned"]]),
              "scanned": report([r for r in rows if r["scanned"]])}
    if args.errors:
        for r in rows:
            for f, (got, conf, want) in r["fields"].items():
                if not same(f, got, want):
                    print(f"{r['name']:<20} {f:<15} got={got!r} conf={conf} want={want!r}")
            if not r["type_ok"] or r["lines"][0] != r["lines"][1]:
                print(f"{r['name']:<20} type_ok={r['type_ok']} lines={r['lines']}")
    if args.json:
        with open(args.json, "w") as f:
            json.dump(result, f, indent=2)
    print(json.dumps(result, indent=1 if not args.errors else None))


if __name__ == "__main__":
    main()
