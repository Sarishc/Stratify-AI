"""The only code that opens an uploaded PDF. It runs as a process of its own, started by pdf.py, which kills it when it takes too long.

It imports nothing from the application and is given no settings, so a hostile file that took it over would find no keys here.
Requests and answers are one line of JSON, followed by as many bytes as the line says.
"""
import io
import json
import resource
import sys

import pdfplumber
import pypdfium2 as pdfium

MIN_WORDS = 8            # fewer embedded words than this means the page is a picture
MAX_CHARS = 15_000       # on one page. A page of dense small print has about 8,000; the time taken grows with the square
MAX_ATTACHMENT = 5_000_000


class Refused(Exception):
    pass


def open_pdf(data: bytes, max_pages: int) -> pdfium.PdfDocument:
    try:
        doc = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        if "password" in str(exc).lower():
            raise Refused("password_protected", "This PDF is password protected. Remove the password and upload it again.") from exc
        raise
    if len(doc) == 0:
        raise ValueError("no pages")
    if len(doc) > max_pages:
        raise Refused("too_many_pages", f"This PDF has {len(doc)} pages. The limit is {max_pages}; split it and upload the parts.")
    return doc


def words(data: bytes, max_pages: int) -> tuple[dict, bytes]:
    """Every page's size and words. Pages without text of their own have none, and are read as pictures."""
    open_pdf(data, max_pages).close()
    pages = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for i, p in enumerate(pdf.pages):
            if len(p.chars) > MAX_CHARS:
                raise Refused("too_much_text", f"Page {i + 1} has more text than a normal page can hold, so it was not read.")
            found = [(w["text"], w["x0"], w["top"], w["x1"], w["bottom"])
                     for w in p.dedupe_chars().extract_words(x_tolerance=1.5, y_tolerance=2, keep_blank_chars=False)]
            p.close()  # frees the parsed page; large files otherwise accumulate
            pages.append([float(p.width), float(p.height), found if len(found) >= MIN_WORDS else None])
    return {}, json.dumps(pages, default=float).encode()


def picture(data: bytes, max_pages: int, index: int, dpi: int) -> tuple[dict, bytes]:
    doc = open_pdf(data, max_pages)
    if not 0 <= index < len(doc):
        return {"missing": True}, b""
    page = doc[index]
    # A page can declare an enormous size; cap the bitmap rather than the memory of the worker.
    scale = min(dpi / 72, (40_000_000 / max(1.0, page.get_width() * page.get_height())) ** 0.5)
    img = page.render(scale=scale).to_pil().convert("RGB")
    doc.close()
    return {"width": img.width, "height": img.height}, img.tobytes()


def attachment(data: bytes, max_pages: int, names: list[str]) -> tuple[dict, bytes]:
    doc = open_pdf(data, max_pages)
    for i in range(min(doc.count_attachments(), 20)):
        item = doc.get_attachment(i)
        if item.get_name().lower() in names:
            found = bytes(item.get_data())
            return {}, found if len(found) <= MAX_ATTACHMENT else b""
    return {}, b""


def main() -> None:
    if sys.platform == "linux":  # macOS does not support this limit
        limit = int(sys.argv[1]) << 20
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    todo, done = sys.stdin.buffer, sys.stdout.buffer
    while line := todo.readline():
        ask = json.loads(line)
        data = todo.read(ask.pop("size"))
        try:
            head, body = {"words": words, "picture": picture, "attachment": attachment}[ask.pop("do")](data, **ask)
        except Refused as exc:
            head, body = {"refused": exc.args}, b""
        except Exception as exc:  # the libraries raise many unrelated types on malformed input
            head, body = {"failed": type(exc).__name__}, b""
        done.write(json.dumps(head | {"size": len(body)}).encode() + b"\n" + body)
        done.flush()


if __name__ == "__main__":
    main()
