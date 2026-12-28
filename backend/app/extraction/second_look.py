"""Read the most important values again, from the picture of the page, and compare.

A PDF can carry text that differs from what it shows: a font that maps its letters wrongly, or text hidden on purpose to
make software read another total than a person sees. On a scan, a second reading of the enlarged spot catches a digit
that was recognized by luck. A difference is never settled here: a person looks.
"""
import re
import unicodedata
from collections.abc import Callable
from difflib import SequenceMatcher

from PIL import Image

from app.extraction import pdf, reader
from app.extraction.types import Field, Note, Page, Word
from app.extraction.validate import FIELDS

NAMES = ("vendor_name", "invoice_number", "issue_date", "due_date", "subtotal", "tax", "total")
DPI = 220
Look = Callable[[dict[str, Field], list[Page]], list[Note]]
# Letters and digits a reader confuses. In a PDF's own text they are certain, so only the picture's reading needs the tolerance.
ALIKE = str.maketrans("OQDILSBZG", "000115826")


def _key(text: str, tolerant: bool) -> str:
    text = unicodedata.normalize("NFKD", text).upper()
    text = re.sub(r"[^A-Z0-9]", "", text.encode("ascii", "ignore").decode())
    return text.translate(ALIKE) if tolerant else text


def _agrees(name: str, expected: str, seen: str, digital: bool) -> bool:
    a, b = _key(expected, digital), _key(seen, digital)
    if not a or a in b:
        return True
    if name == "vendor_name":  # stylised letters: nearly the same is the same
        return SequenceMatcher(None, a, b).ratio() >= 0.8
    return False


def _words(page: Page, box: list[float]) -> list[Word]:
    x0, y0, x1, y1 = box[0] * page.width, box[1] * page.height, box[2] * page.width, box[3] * page.height
    return [w for w in page.words if x0 - 1 <= (w.x0 + w.x1) / 2 <= x1 + 1 and y0 - 1 <= w.cy <= y1 + 1]


def _read(img: Image.Image, box: list[float], margin: float, enlarge: float = 1) -> str:
    x0, y0, x1, y1 = box[0] * img.width, box[1] * img.height, box[2] * img.width, box[3] * img.height
    pad = (y1 - y0) * margin
    crop = img.crop((int(max(0, x0 - 1.6 * pad)), int(max(0, y0 - pad)), int(min(img.width, x1 + 1.6 * pad)) + 1, int(min(img.height, y1 + pad)) + 1))
    if enlarge != 1:
        crop = crop.resize((int(crop.width * enlarge) + 1, int(crop.height * enlarge) + 1), Image.Resampling.LANCZOS)
    return reader.read_text(crop)


def of(data: bytes, mime: str) -> Look | None:
    """The check for one file; None where there is no picture to look at (spreadsheets)."""
    if mime != "application/pdf" and not mime.startswith("image/"):
        return None
    return lambda fields, pages: look(data, mime, fields, pages)


def look(data: bytes, mime: str, fields: dict[str, Field], pages: list[Page]) -> list[Note]:
    wanted: dict[int, list[str]] = {}
    for name in NAMES:
        f = fields.get(name)
        if f and f.value and f.bbox and f.page and " + " not in (f.source_text or ""):  # a sum has no single place
            wanted.setdefault(f.page, []).append(name)
    notes = []
    for number, names in wanted.items():
        page = next(p for p in pages if p.number == number)
        img = _picture(data, mime, number)
        for name in names:
            box = fields[name].bbox or []
            words = _words(page, box)
            expected = " ".join(w.text for w in words)
            for margin, enlarge in ((0.25, 1.0), (0.12, 1.6), (0.45, 1.3)):
                seen = _read(img, box, margin, enlarge)
                if _agrees(name, expected, seen, not page.ocr):
                    break
            else:
                fields[name].confidence = min(fields[name].confidence, 0.5)
                label = FIELDS[name][0]
                notes.append(Note("second_look", f"{label}: the file's own text says “{expected[:60]}”, but the page shows “{seen[:60]}”. Check the document."
                                  if not page.ocr else f"{label}: read as “{expected[:60]}” and then as “{seen[:60]}”. Check the document.", name))
    return notes


def _picture(data: bytes, mime: str, number: int) -> Image.Image:
    if mime.startswith("image/"):
        return reader.open_image(data)
    img = pdf.picture(data, number - 1, DPI)
    if img is None:
        raise pdf.CORRUPT
    return img
