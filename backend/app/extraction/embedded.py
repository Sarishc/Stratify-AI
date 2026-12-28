"""E-invoices (Factur-X, ZUGFeRD) carry their data inside the PDF as well as on the page. The two can differ, by accident or
on purpose. What is printed is what is recorded; a difference is shown to a person."""
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation

from app.core.logging import log
from app.extraction import pdf
from app.extraction.types import Field, Note
from app.extraction.validate import FIELDS

NAMES = ("factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml")
MAX_BYTES = 5_000_000
PLACES = {"invoice_number": ("ExchangedDocument/ID", "HeaderExchangedDocument/ID"), "currency": (".//InvoiceCurrencyCode",),
          "issue_date": ("ExchangedDocument/IssueDateTime/DateTimeString", "HeaderExchangedDocument/IssueDateTime/DateTimeString"),
          "due_date": (".//DueDateDateTime/DateTimeString",), "total": (".//GrandTotalAmount",)}


def values(data: bytes) -> dict[str, str]:
    """The file's own data, or nothing. A damaged or hostile attachment is not worth failing the document for."""
    xml = pdf.attachment(data, NAMES)
    if not xml or len(xml) > MAX_BYTES or b"<!DOCTYPE" in xml or b"<!ENTITY" in xml or b"\x00" in xml:
        return {}  # entities can be used to exhaust memory or read files; real e-invoices have none
    try:
        root = ET.fromstring(xml)  # noqa: S314 - refused above when it declares entities
    except ET.ParseError:
        log.info("embedded_data_unreadable")
        return {}
    for e in root.iter():
        e.tag = str(e.tag).rsplit("}", 1)[-1]
    out = {}
    for name, paths in PLACES.items():
        text = next((t.strip() for p in paths if (t := root.findtext(p)) and t.strip()), None)
        if text and name.endswith("_date"):
            text = f"{text[:4]}-{text[4:6]}-{text[6:8]}" if len(text) == 8 and text.isdigit() else None
        if text:
            out[name] = text[:100]
    return out


def compare(data: bytes, fields: dict[str, Field]) -> list[Note]:
    notes = []
    for name, theirs in values(data).items():
        mine = fields.get(name)
        if not (mine and mine.value) or _same(name, mine.value, theirs):
            continue
        mine.confidence = min(mine.confidence, 0.5)
        notes.append(Note("embedded_data", f"{FIELDS[name][0]}: the page says “{mine.value}”, but the data stored in this e-invoice says “{theirs}”.", name))
    return notes


def _same(name: str, a: str, b: str) -> bool:
    if name == "total":
        try:
            return abs(Decimal(a)) == abs(Decimal(b))
        except InvalidOperation:
            return False
    return "".join(a.split()).lower() == "".join(b.split()).lower()
