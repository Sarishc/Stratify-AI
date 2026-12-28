"""Compare ways of reading the same PDF invoices: python -m evals.methods --sets broadcast,ipp --n 30

layout   the text stored in the PDF, with the position of every word (what the product does)
plain    the same text, line by line, as a program sees it that ignores columns
ocr      pictures of the same pages, read by the local OCR engine
Reading with an AI service is compared by evals/ai_compare.py, because it sends pages away and costs money.
"""
import argparse
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

from app.extraction import engine, pdf, reader
from app.extraction.types import Page
from evals.external import CRITICAL, cached_read, choose, load, same


def flat(page: Page) -> Page:
    """The page with its columns closed up: every line starts at the left and has one space between words."""
    words, lines = [], []
    for w in sorted(page.words, key=lambda w: (w.y0 + w.y1) / 2):
        if lines and abs((w.y0 + w.y1) / 2 - lines[-1][0]) < (w.y1 - w.y0) * 0.5:
            lines[-1][1].append(w)
        else:
            lines.append(((w.y0 + w.y1) / 2, [w]))
    for _, line in lines:
        x = 20.0
        for w in sorted(line, key=lambda w: w.x0):
            width = 0.5 * (w.y1 - w.y0) * len(w.text)
            words.append(replace(w, x0=x, x1=x + width))
            x += width + 0.25 * (w.y1 - w.y0)
    return replace(page, words=words)


def one(job):
    case, method = job
    data = load(case.load)
    start = time.perf_counter()
    if method == "ocr":
        pages, how = [reader._ocr(pdf.picture(data, i, 200), i + 1) for i in range(len(pdf.words(data)))], "ocr"
    else:
        (pages, how), _ = cached_read(data, "application/pdf")
        pages = [flat(p) for p in pages] if method == "plain" else pages
    spent = time.perf_counter() - start
    out = engine.from_pages(pages, how)
    right = given = asked = 0
    for name in CRITICAL:
        if (want := case.truth.get(name)) is None:
            continue
        got = out.fields[name].value if name in out.fields else None
        asked, given = asked + 1, given + (got is not None)
        right += got is not None and same(name, got, want, case.corpus)
    return case.corpus, method, right, given, asked, engine.is_clean(out, 0.85), spent


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sets", default="broadcast")
    p.add_argument("--methods", default="layout,plain,ocr")
    p.add_argument("--n", type=int, default=30)
    p.add_argument("--workers", type=int, default=3)
    a = p.parse_args()
    cases = [c for s in a.sets.split(",") for c in choose(s, "opened")[:a.n] if load(c.load)[:4] == b"%PDF"]
    with ProcessPoolExecutor(a.workers) as pool:
        rows = list(pool.map(one, [(c, m) for m in a.methods.split(",") for c in cases]))
    print("set|method|documents|key fields right|all right|passed|passed wrong|seconds per document")
    for corpus, method in sorted({r[:2] for r in rows}):
        mine = [r for r in rows if r[:2] == (corpus, method)]
        print(corpus, method, len(mine), round(sum(r[2] for r in mine) / sum(r[4] for r in mine), 4), round(sum(r[2] == r[4] for r in mine) / len(mine), 3),
              sum(r[5] for r in mine), sum(r[5] and r[2] != r[4] for r in mine), round(sum(r[6] for r in mine) / len(mine), 2), sep="|")
