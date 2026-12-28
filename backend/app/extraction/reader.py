"""Turn an uploaded file into positioned words: embedded PDF text, OCR, or spreadsheet cells."""
import csv
import io
import statistics
import threading
import time
import unicodedata
import warnings
import zipfile

import numpy as np
import openpyxl
from PIL import Image, ImageOps
from rapidocr import RapidOCR

from app.core.config import get_settings
from app.extraction import pdf
from app.extraction.pdf import CORRUPT
from app.extraction.types import Page, UnreadableDocument, Word

Image.MAX_IMAGE_PIXELS = 60_000_000
OCR_DPI = 200
OCR_SECONDS = 480          # for one document: 50 pages at up to 9 s. The job is stopped at 570
MAX_ROWS, MAX_COLS = 2000, 40


def read(data: bytes, mime: str) -> tuple[list[Page], str]:
    """Return (pages, method). Method is text, ocr, mixed or cells."""
    if mime == "application/pdf":
        pages = _pdf(data)
    elif mime.startswith("image/"):
        pages = [_ocr(open_image(data), 1)]
    else:
        return [_grid(rows(data, mime))], "cells"
    if not any(p.words for p in pages):
        raise UnreadableDocument("no_text", "No readable text was found. Try a sharper scan or a photo in good light.")
    kinds = {p.ocr for p in pages if p.words}
    return pages, "mixed" if len(kinds) == 2 else ("ocr" if True in kinds else "text")


def open_image(data: bytes) -> Image.Image:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data), formats=["JPEG", "PNG"])
            img.load()
            return ImageOps.exif_transpose(img).convert("RGB")
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise UnreadableDocument("image_too_large", "This image has too many pixels. Export it at a lower "
                                 "resolution.") from exc
    except (OSError, SyntaxError, ValueError) as exc:
        raise CORRUPT from exc


def picture(data: bytes, mime: str, number: int) -> bytes | None:
    """One page as a picture for people to look at. None if there is no such page."""
    out = io.BytesIO()
    if mime == "application/pdf":
        img = pdf.picture(data, number - 1, 130)
        if img is None:
            return None
        img.save(out, "PNG")
    elif mime.startswith("image/") and number == 1:
        img = open_image(data)
        img.thumbnail((1700, 2400))
        img.save(out, "JPEG")
    else:
        return None
    return out.getvalue()


def _pdf(data: bytes) -> list[Page]:
    pages: list[Page] = []
    deadline = time.monotonic() + OCR_SECONDS
    for i, (width, height, words) in enumerate(pdf.words(data)):
        if words is not None:
            pages.append(Page(i + 1, width, height, [Word(*w) for w in words]))
        elif (img := pdf.picture(data, i, OCR_DPI)) is not None:
            pages.append(_ocr(img, i + 1, deadline))
    return pages


# The recognition models are inside the package, so reading a scan needs no network. One set per process, made on first
# use: a loaded engine must not be carried into the worker's child processes.
_engine: RapidOCR | None = None
_engine_lock = threading.Lock()
_reading = threading.Lock()  # the engine remembers the switches of its last call


def engine() -> RapidOCR:
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = RapidOCR(params={"Global.log_level": "critical", "Global.max_side_len": 1600, "Global.text_score": 0.3,
                                       "EngineConfig.onnxruntime.intra_op_num_threads": get_settings().ocr_threads,
                                       "EngineConfig.onnxruntime.inter_op_num_threads": 1})
    return _engine


def read_text(img: Image.Image) -> str:
    """The text of one line cut from a page."""
    with _reading:
        found = engine()(np.asarray(img)[:, :, ::-1], use_det=False, use_cls=False, use_rec=True)
    return " ".join(found.txts or ())


def _ocr(img: Image.Image, number: int, deadline: float | None = None) -> Page:
    if deadline and time.monotonic() > deadline:
        raise UnreadableDocument("ocr_timeout", "Reading this scan took too long. Split it into smaller files, or use a cleaner scan.")
    with _reading:
        found = engine()(np.asarray(img)[:, :, ::-1], use_det=True, use_cls=True, use_rec=True, return_word_box=True)
    if not found.txts:
        return Page(number, img.width, img.height, [], ocr=True)
    words, slopes = [], []
    for box, text, score, parts in zip(found.boxes, found.txts, found.scores, found.word_results, strict=True):
        left, right = box[:, 0].min(), box[:, 0].max()
        if right - left > img.width * 0.12:
            slopes.append((box[1][1] - box[0][1]) / max(1.0, box[1][0] - box[0][0]))
        pieces = [(t, s, np.asarray(b, dtype=float)) for t, s, b in parts if t] or [(text, score, box)]
        for piece, sure, quad in pieces:
            piece = unicodedata.normalize("NFKC", piece).strip()
            if not any(c.isalnum() or c in "$€£₹#-&" for c in piece):
                continue
            # A sloping word's outline is taller than its letters. Its centre and its own height are what lines are made from.
            height = float(np.hypot(*(quad[3] - quad[0])))
            centre = float(quad[:, 1].mean())
            words.append(Word(piece, float(quad[:, 0].min()), centre - height / 2, float(quad[:, 0].max()), centre + height / 2, round(float(sure), 3)))
    return Page(number, img.width, img.height, words, ocr=True, skew=statistics.median(slopes) if slopes else 0.0)


def rows(data: bytes, mime: str) -> list[list[str]]:
    """Cells of a CSV file or of the first non-empty worksheet."""
    try:
        if mime == "text/csv":
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("cp1252")
            sample = text[:4096]
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel
            table = [r[:MAX_COLS] for _, r in zip(range(MAX_ROWS), csv.reader(io.StringIO(text), dialect), strict=False)]
        else:
            table = _xlsx(data)
    except UnreadableDocument:
        raise
    except Exception as exc:  # openpyxl and csv raise many unrelated types on malformed input
        raise CORRUPT from exc
    table = [[str(c).strip() for c in r] for r in table]
    if not any(any(r) for r in table):
        raise UnreadableDocument("empty_file", "This spreadsheet has no data in it.")
    return table


def _xlsx(data: bytes) -> list[list[str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > 200_000_000:
            raise UnreadableDocument("file_too_large", "This workbook is too large when unpacked.")
    book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        for sheet in book.worksheets:
            table = [[_cell(c) for c in r] for r in
                     sheet.iter_rows(max_row=MAX_ROWS, max_col=MAX_COLS, values_only=True)]
            if any(any(r) for r in table):
                return table
        return []
    finally:
        book.close()


def _cell(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "date"):
        return value.date().isoformat()
    if isinstance(value, float):
        return format(round(value, 4), "f").rstrip("0").rstrip(".") if value != int(value) else str(int(value))
    return str(value)


def _grid(table: list[list[str]]) -> Page:
    # Cells become words on a wide virtual page, so spreadsheets use the same rules as printed documents.
    col, row = 1000.0, 20.0
    words = [Word(cell, c * col, r * row, c * col + 900, r * row + 10)
             for r, cells in enumerate(table) for c, cell in enumerate(cells) if cell]
    return Page(1, col * max(len(r) for r in table), row * len(table), words)
