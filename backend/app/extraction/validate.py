"""Business rules. Runs after extraction and again after every edit, on canonical values."""
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from app.extraction.types import Field, Item, Note

FIELDS: dict[str, tuple[str, str]] = {  # name -> (label, type)
    "vendor_name": ("Vendor", "text"), "invoice_number": ("Document number", "text"),
    "issue_date": ("Document date", "date"), "due_date": ("Due date", "date"),
    "po_number": ("PO number", "text"), "payment_terms": ("Payment terms", "text"),
    "currency": ("Currency", "currency"), "subtotal": ("Subtotal", "money"), "discount": ("Discount", "money"),
    "shipping": ("Shipping", "money"), "tax": ("Tax", "money"), "total": ("Total", "money"),
}
DOC_TYPES = {"invoice": "Invoice", "receipt": "Receipt", "purchase_order": "Purchase order",
             "credit_note": "Credit note", "bank_statement": "Bank statement",
             "financial_report": "Financial report", "other": "Other"}
REQUIRED = {
    "invoice": ("vendor_name", "invoice_number", "issue_date", "currency", "total"),
    "credit_note": ("vendor_name", "invoice_number", "issue_date", "currency", "total"),
    "purchase_order": ("vendor_name", "invoice_number", "issue_date", "currency", "total"),
    "receipt": ("vendor_name", "issue_date", "currency", "total"),
}
CENT = Decimal("0.01")
LEAST_SURE = Decimal("0.85")  # below this a value always goes to a person; an organization can only ask for more
CODES = frozenset({"missing_field", "unknown_type", "total_mismatch", "line_items_mismatch", "line_math", "tax_rate_mismatch", "negative_total", "zero_total",
                   "high_tax", "due_before_issue", "future_date", "unproven_total", "terms_mismatch", "same_number", "untaxed"})


@dataclass
class Check:
    notes: list[Note]
    reconciled: bool  # the parts add up to the total


AMOUNTS = ("subtotal", "discount", "tax", "shipping", "total")


def _dec(fields: dict[str, Field], name: str) -> Decimal | None:
    f = fields.get(name)
    return Decimal(f.value) if f and f.value else None


def check(doc_type: str, fields: dict[str, Field], items: list[Item], today: date | None = None,
          required_custom: dict[str, str] | None = None) -> Check:
    notes: list[Note] = []
    today = today or date.today()

    def add(code: str, message: str, field: str | None = None, severity: str = "error") -> None:
        notes.append(Note(code, message, field, severity))

    for name in REQUIRED.get(doc_type, ()):
        if not (fields.get(name) and fields[name].value):
            add("missing_field", f"{FIELDS[name][0]} was not found on the document.", name)
    for name, label in (required_custom or {}).items():
        if not (fields.get(name) and fields[name].value):
            add("missing_field", f"{label} was not found on the document.", name)
    if doc_type == "other":
        add("unknown_type", "The type of this document was not recognized. Choose it before approving.")

    total, subtotal = _dec(fields, "total"), _dec(fields, "subtotal")
    tax, discount, shipping = (_dec(fields, n) or Decimal(0) for n in ("tax", "discount", "shipping"))
    amounts = [Decimal(i.amount) for i in items if i.amount]
    item_sum = sum(amounts, Decimal(0))
    complete = bool(amounts) and len(amounts) == len(items)
    slack = CENT * max(1, len(amounts) // 2)  # each line is rounded on its own
    reconciled = False

    # The same printed number, taken for two fields, proves nothing about itself.
    apart = not (total is not None and subtotal is not None and fields["total"].bbox and fields["total"].bbox == fields["subtotal"].bbox
                 and fields["total"].page == fields["subtotal"].page)
    if total is not None and subtotal is not None:
        expected = subtotal - discount + tax + shipping
        # Some documents print the subtotal after the discount.
        if min(abs(expected - total), abs(expected + discount - total)) <= CENT:
            reconciled = apart
        else:
            add("total_mismatch", f"Subtotal, discount, tax and shipping come to {expected:,.2f}, but the total is "
                f"{total:,.2f} (difference {abs(expected - total):,.2f}).", "total")
    if complete:
        targets = [subtotal, subtotal + discount if subtotal is not None else None] if subtotal is not None else (
            [total, total - tax - shipping + discount] if total is not None else [])
        targets = [t for t in targets if t is not None]
        if targets and min(abs(item_sum - t) for t in targets) > slack:
            add("line_items_mismatch", f"Line items add up to {item_sum:,.2f}, but the "
                f"{'subtotal' if subtotal is not None else 'total'} is {targets[0]:,.2f}.",
                "subtotal" if subtotal is not None else "total")
        elif targets and subtotal is None:
            reconciled = True
    for n, i in enumerate(items, 1):
        if i.quantity and i.unit_price and i.amount:
            expected = Decimal(i.quantity) * Decimal(i.unit_price)
            if abs(expected - Decimal(i.amount)) > CENT:
                add("line_math", f"Line {n}: {i.quantity} × {i.unit_price} is {expected:,.2f}, not "
                    f"{Decimal(i.amount):,.2f}.", None, "warning")
    printed = fields.get("tax")
    rate = re.findall(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,4})?)\s*%", printed.source_text or "") if printed and printed.value else []
    # One rate on one line, not limited to part of the document ("VAT 15% on fees").
    if len(rate) == 1 and tax and not re.search(r"\bon\b|\+", printed.source_text or ""):
        share = Decimal(rate[0].replace(",", ".")) / 100
        net = subtotal if subtotal is not None else total - tax if total is not None else None
        bases = [b for b in (net, net - discount, net - discount + shipping, net + shipping) if b is not None] if net is not None else []
        if bases and min(abs(b * share - tax) for b in bases) > max(CENT * 5, abs(tax) * Decimal("0.005")):
            add("tax_rate_mismatch", f"The document says {rate[0]}% tax, which on {net:,.2f} is {net * share:,.2f}, not {tax:,.2f}.", "tax", "warning")
    if total and not reconciled and doc_type in ("invoice", "credit_note", "purchase_order") and not any(
            n.code in ("total_mismatch", "line_items_mismatch") for n in notes):
        add("unproven_total", "Nothing else on the document confirms the total. Compare it with the page.", "total", "warning")
    if printed and printed.value and not tax and any(Decimal(r.replace(",", ".")) for r in rate):
        add("untaxed", f"A tax rate of {rate[0]}% is printed, but the tax was read as zero.", "tax", "warning")
    if total is not None and total < 0 and doc_type != "credit_note":
        add("negative_total", "The total is negative. Is this a credit note?", "total")
    if total == 0:
        add("zero_total", "The total is zero.", "total", "warning")
    if total and tax > abs(total) / 2:
        add("high_tax", "The tax is more than half of the total.", "tax", "warning")

    issued = date.fromisoformat(fields["issue_date"].value) if fields.get("issue_date") and fields["issue_date"].value else None
    due = date.fromisoformat(fields["due_date"].value) if fields.get("due_date") and fields["due_date"].value else None
    if issued and due and due < issued:
        add("due_before_issue", "The due date is before the document date.", "due_date")
    if issued and due and (days := term_days(fields["payment_terms"].value if fields.get("payment_terms") else None)) is not None \
            and due != issued + timedelta(days=days):
        add("terms_mismatch", f"The terms say {days} days, but the due date is {(due - issued).days} days after the document date.", "due_date", "warning")
    number, order = (re.sub(r"\W", "", (fields[n].value or "") if fields.get(n) else "").lower() for n in ("invoice_number", "po_number"))
    if number and number == order:
        add("same_number", "The document number and the purchase order number are the same. One of them may be misread.", "invoice_number", "warning")
    if issued and issued > today + timedelta(days=7):
        add("future_date", "The document date is in the future.", "issue_date", "warning")
    return Check(notes, reconciled)


def term_days(terms: str | None) -> int | None:
    """The days a customer has to pay, when the terms say so plainly."""
    if not terms or re.search(r"month|monat|mois", terms, re.I):
        return None
    if re.search(r"receipt", terms, re.I):
        return 0
    found = re.findall(r"net\s*(\d{1,3})", terms, re.I) or re.findall(r"^(\d{1,3})\s+days", terms, re.I)
    return int(found[-1]) if found else None


def disputed(notes: list[Note]) -> frozenset[str]:
    """Fields two readings disagree on. Arithmetic must not lift them again."""
    return frozenset(n.field for n in notes if n.field and n.code in ("readers_disagree", "second_look", "embedded_data"))


def calibrate(fields: dict[str, Field], checked: Check, disputed: frozenset[str] = frozenset()) -> None:
    """Arithmetic is independent evidence: it raises confidence in amounts that agree, and lowers the rest.

    A value two readers disagree on stays low: a person has to look at it.
    """
    amounts = [fields[n] for n in AMOUNTS if n in fields and n not in disputed]
    if checked.reconciled:
        for f in amounts:
            f.confidence = max(f.confidence, 0.97)
    elif any(n.code == "total_mismatch" for n in checked.notes):
        for f in amounts:
            f.confidence = min(f.confidence, 0.5)
