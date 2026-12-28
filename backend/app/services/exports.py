"""CSV, Excel and JSON exports."""
import csv
import io
import json
from collections.abc import Iterable
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Font

from app.models import CustomField, Document

BASE = ["id", "document_type", "status", "vendor", "document_number", "document_date", "due_date", "po_number",
        "payment_terms", "currency", "subtotal", "discount", "shipping", "tax", "total"]
TAIL = ["approved_at", "file_name"]
LINES = ["document_id", "document_number", "vendor", "currency", "line", "description", "quantity", "unit_price", "amount"]
FIELD = {"vendor": "vendor_name", "document_number": "invoice_number", "document_date": "issue_date"}


def record(doc: Document, custom: list[CustomField]) -> dict:
    values = {f.name: f.value for f in doc.fields}
    row = {k: values.get(FIELD.get(k, k)) for k in BASE}
    row |= {"id": str(doc.id), "document_type": doc.doc_type, "status": doc.status}
    row |= {c.key: values.get(f"custom:{c.key}") for c in custom}
    row |= {"approved_at": doc.reviewed_at.isoformat() if doc.status == "approved" else None,
            "file_name": doc.original_filename}
    return row


def lines(doc: Document) -> list[dict]:
    return [{"document_id": str(doc.id), "document_number": doc.invoice_number, "vendor": doc.vendor_name,
             "currency": doc.currency, "line": n, "description": i.description, "quantity": plain(i.quantity),
             "unit_price": plain(i.unit_price), "amount": plain(i.amount)} for n, i in enumerate(doc.line_items, 1)]


def plain(value: Decimal | None) -> str | None:
    if value is None:
        return None
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


NUMERIC = {"subtotal", "discount", "shipping", "tax", "total", "quantity", "unit_price", "amount", "line"}


def safe(key: str, value):
    """Text that a spreadsheet would run as a formula is escaped: documents are untrusted input."""
    if isinstance(value, str) and key not in NUMERIC and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def to_csv(header: list[str], rows: Iterable[dict]) -> bytes:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(header)
    for r in rows:
        w.writerow([safe(k, r.get(k)) if r.get(k) is not None else "" for k in header])
    return b"\xef\xbb\xbf" + out.getvalue().encode()  # the mark makes Excel read UTF-8


def to_xlsx(header: list[str], rows: list[dict], line_rows: list[dict]) -> bytes:
    book = Workbook()
    for title, head, data in (("Documents", header, rows), ("Line items", LINES, line_rows)):
        sheet = book.active if title == "Documents" else book.create_sheet()
        sheet.title = title
        sheet.append(head)
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        sheet.freeze_panes = "A2"
        for r in data:
            sheet.append([Decimal(r[k]) if k in NUMERIC and r.get(k) is not None else safe(k, r.get(k)) for k in head])
        for column, k in zip(sheet.columns, head, strict=True):
            sheet.column_dimensions[column[0].column_letter].width = 36 if k in ("vendor", "description", "file_name", "id", "document_id") else 16
            if k in NUMERIC - {"line", "quantity"}:
                for cell in column[1:]:
                    cell.number_format = "#,##0.00"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def to_json(docs: list[Document], custom: list[CustomField]) -> bytes:
    return json.dumps([record(d, custom) | {"line_items": [{k: v for k, v in ln.items() if k in LINES[4:]} for ln in lines(d)]}
                       for d in docs], indent=2, ensure_ascii=False).encode()


def header(custom: list[CustomField]) -> list[str]:
    return BASE + [c.key for c in custom] + TAIL
