"""Synthetic financial documents with known answers. No real company or customer data.

Three splits. DEV layouts were used while writing the rules. HELDOUT layouts were scored once, then
used for fixes. BLIND layouts were added afterwards; their first score is the honest one to quote,
and any later fix prompted by them must be measured on layouts added after it.
"""
import io
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

import pypdfium2 as pdfium
from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import A4, letter
from reportlab.pdfgen.canvas import Canvas

from app.extraction.parse import canonical

D = Decimal


def q(x: Decimal) -> Decimal:
    return x.quantize(D("0.01"), ROUND_HALF_UP)


@dataclass
class Doc:
    kind: str
    vendor: str
    domain: str
    number: str
    issued: date
    due: date | None
    currency: str
    po: str | None
    terms: str | None
    items: list[tuple[str, Decimal, Decimal, Decimal]]
    discount: Decimal
    shipping: Decimal
    rate: Decimal
    tax: Decimal
    subtotal: Decimal
    total: Decimal
    buyer: str
    absent: set[str] = field(default_factory=set)  # fields the layout does not print

    def truth(self) -> dict[str, str | None]:
        t = {
            "vendor_name": self.vendor, "invoice_number": self.number, "issue_date": self.issued.isoformat(),
            "due_date": self.due.isoformat() if self.due else None, "currency": self.currency,
            "po_number": self.po, "payment_terms": self.terms, "subtotal": canonical(self.subtotal),
            "discount": canonical(self.discount) if self.discount else None,
            "shipping": canonical(self.shipping) if self.shipping else None,
            "tax": canonical(self.tax), "total": canonical(self.total),
        }
        return {k: None if k in self.absent else v for k, v in t.items()}


VENDORS = [("Harbor Light Electrical Ltd", "harborlight.example"), ("Pinecrest Office Supply Co.", "pinecrest.example"),
           ("Northfield Janitorial Services", "northfieldjanitorial.example"), ("Bluewater Freight LLC", "bluewaterfreight.example"),
           ("Marlowe & Finch", "marlowefinch.example"), ("Quillon Studio", "quillon.example"),
           ("Tessera Print Works", "tesseraprint.example"), ("Oakhurst Catering Inc.", "oakhurst.example"),
           ("Vantage IT Solutions GmbH", "vantage-it.example"), ("Rowan Garden Centre", "rowangarden.example"),
           ("Kestrel Hydraulics", "kestrelhydraulics.example"), ("Delmar Packaging", "delmarpack.example")]
BUYERS = ["Acorn Dental Group", "Whitfield Architects LLP", "Summit Row Housing", "Lakeside Primary School", "Copperline Brewing"]
GOODS = ["LED panel light 600x600", "Copy paper A4 box", "Quarterly deep clean", "Consulting hours - migration", "Pallet delivery zone 2",
         "Custom letterhead printing", "Catering lunch buffet", "Hydraulic hose 3/8 in", "Corrugated boxes medium", "Network switch 24 port",
         "Potting soil 40L", "Design retainer March", "Safety gloves (pair)", "Extension cable 10m", "Annual support plan",
         "Delivery charge", "Window film installation", "Toner cartridge black", "Desk lamp", "Filter replacement kit"]


def make(rng: random.Random, kind: str, currency: str = "USD", lines: int | None = None, plain: bool = False) -> Doc:
    vendor, domain = rng.choice(VENDORS)
    items = []
    for name in rng.sample(GOODS, k=min(len(GOODS), lines or rng.randint(1, 6))) + \
            [f"Spare part {i:03d}" for i in range(max(0, (lines or 0) - len(GOODS)))]:
        qty = D(rng.choice([1, 2, 3, 4, 5, 8, 10, 12, 24])) if rng.random() < 0.85 else D("2.5")
        price = q(D(rng.randint(150, 90000)) / 100)
        items.append((name, qty, price, q(qty * price)))
    subtotal = sum((i[3] for i in items), D(0))
    discount = q(subtotal * D("0.05")) if not plain and rng.random() < 0.3 else D(0)
    shipping = q(D(rng.randint(500, 4500)) / 100) if not plain and rng.random() < 0.3 else D(0)
    rate = {"USD": D("8.25"), "EUR": D("19"), "GBP": D("20"), "CAD": D("5"), "INR": D("18"), "AUD": D("10")}[currency]
    tax = q((subtotal - discount) * rate / 100)
    issued = date(2026, 1, 1) + timedelta(days=rng.randint(0, 330))
    days = rng.choice([14, 30, 45, 60])
    prefix = {"invoice": "INV-", "receipt": "", "purchase_order": "PO-", "credit_note": "CN-"}[kind]
    return Doc(kind, vendor, domain, f"{prefix}{rng.randint(10000, 99999)}", issued, issued + timedelta(days=days), currency,
               f"PO-{rng.randint(1000, 9999)}", f"Net {days}", items, discount, shipping, rate, tax, subtotal,
               subtotal - discount + tax + shipping, rng.choice(BUYERS))


SYM = {"USD": "$", "EUR": "€", "GBP": "£", "CAD": "$", "AUD": "$", "INR": "INR "}


def us(x: Decimal, sym: str = "") -> str:
    return f"{sym}{x:,.2f}"


def eu(x: Decimal, sym: str = "") -> str:
    s = f"{x:,.2f}".translate(str.maketrans(",.", ".,"))
    return f"{s} {sym}".strip()


class Pen:
    def __init__(self, size=letter):
        self.buf = io.BytesIO()
        self.c = Canvas(self.buf, pagesize=size, invariant=1)
        self.w, self.h = size

    def t(self, x, y, s, size=10, bold=False, align="l"):
        self.c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        {"l": self.c.drawString, "r": self.c.drawRightString, "c": self.c.drawCentredString}[align](x, self.h - y, str(s))

    def rule(self, y, x0=50, x1=None):
        self.c.line(x0, self.h - y, x1 or self.w - 50, self.h - y)

    def done(self) -> bytes:
        self.c.save()
        return self.buf.getvalue()


def _qty(x: Decimal) -> str:
    return f"{x.normalize():f}"


def _totals(p: Pen, y, d: Doc, x1, x2, m, names, size=10, gap=16) -> float:
    rows = [(names["subtotal"], d.subtotal)]
    if d.discount:
        rows.append((names["discount"], -d.discount))
    rows.append((names["tax"].format(r=_qty(d.rate)), d.tax))
    if d.shipping:
        rows.append((names["shipping"], d.shipping))
    for label, v in rows:
        p.t(x1, y, label, size)
        p.t(x2, y, m(v), size, align="r")
        y += gap
    p.t(x1, y + 3, names["total"], size + 2, True)
    p.t(x2, y + 3, m(d.total), size + 2, True, "r")
    return y + 3


# --- DEV -----------------------------------------------------------------------------------------

def classic(d: Doc) -> bytes:
    p, m = Pen(), lambda v: us(v, "$")
    p.t(50, 60, d.vendor, 16, True)
    p.t(50, 76, "418 Mill Road, Austin, TX 78701", 9)
    p.t(50, 88, f"billing@{d.domain}", 9)
    p.t(560, 62, "INVOICE", 22, True, "r")
    for i, (a, b) in enumerate((("Invoice Number:", d.number), ("Invoice Date:", d.issued.strftime("%B %d, %Y")),
                                ("Due Date:", d.due.strftime("%B %d, %Y")), ("PO Number:", d.po), ("Terms:", d.terms))):
        p.t(390, 95 + i * 15, a, 10, True)
        p.t(560, 95 + i * 15, b, 10, align="r")
    p.t(50, 130, "Bill To:", 10, True)
    p.t(50, 144, d.buyer)
    p.t(50, 157, "77 Station Street, Dallas, TX 75201", 9)
    y = 210
    for x, s, a in ((50, "Description", "l"), (370, "Qty", "r"), (460, "Unit Price", "r"), (560, "Amount", "r")):
        p.t(x, y, s, 10, True, a)
    p.rule(y + 5)
    for n, qty, price, amt in d.items:
        y += 18
        p.t(50, y, n)
        p.t(370, y, _qty(qty), align="r")
        p.t(460, y, m(price), align="r")
        p.t(560, y, m(amt), align="r")
    _totals(p, y + 34, d, 400, 560, m, dict(subtotal="Subtotal", discount="Discount", tax="Sales Tax ({r}%)", shipping="Shipping", total="Total"))
    p.t(50, 740, "Thank you for your business.", 9)
    return p.done()


def euro(d: Doc) -> bytes:
    p, m = Pen(A4), lambda v: eu(v, "€")
    p.t(50, 55, d.vendor, 13, True)
    p.t(50, 70, "Lindenweg 12, 80331 Munich, Germany", 8)
    p.t(50, 81, "VAT ID: DE811234567", 8)
    p.t(50, 130, "To", 9)
    p.t(50, 143, d.buyer)
    p.t(50, 200, "Invoice", 20, True)
    d.absent |= {"po_number", "payment_terms"}
    for x, a, b in ((50, "Invoice no.", d.number), (190, "Invoice date", d.issued.strftime("%d.%m.%Y")), (330, "Due date", d.due.strftime("%d.%m.%Y"))):
        p.t(x, 225, a, 8)
        p.t(x, 238, b, 10, True)
    y = 280
    for x, s, a in ((50, "Pos", "l"), (90, "Item", "l"), (340, "Quantity", "r"), (430, "Price", "r"), (540, "Total", "r")):
        p.t(x, y, s, 9, True, a)
    for i, (n, qty, price, amt) in enumerate(d.items, 1):
        y += 17
        p.t(50, y, i)
        p.t(90, y, n)
        p.t(340, y, _qty(qty).replace(".", ","), align="r")
        p.t(430, y, eu(price), align="r")
        p.t(540, y, eu(amt), align="r")
    _totals(p, y + 30, d, 340, 540, m, dict(subtotal="Net amount", discount="Discount", tax="VAT {r}%", shipping="Delivery fee", total="Total amount"))
    p.t(50, 790, f"{d.vendor} · www.{d.domain} · IBAN DE00 0000 0000 0000 0000 00", 7)
    return p.done()


def till(d: Doc) -> bytes:
    p, y = Pen((226, 420 + 14 * len(d.items))), 28
    p.t(113, y, d.vendor, 11, True, "c")
    p.t(113, y + 13, "9 Market Square, Boston, MA 02108", 7, align="c")
    p.t(113, y + 24, "Tel 555-0142", 7, align="c")
    d.due = d.po = d.terms = None
    d.absent |= {"invoice_number"} if d.number.isdigit() and int(d.number) % 2 else set()
    p.t(12, y + 44, d.issued.strftime("%m/%d/%Y") + " 14:32", 8)
    if "invoice_number" not in d.absent:
        p.t(214, y + 44, f"Receipt #{d.number}", 8, align="r")
    y += 64
    for n, qty, _, amt in d.items:
        p.t(12, y, f"{_qty(qty)} x {n}" if qty != 1 else n, 8)
        p.t(214, y, us(amt), 8, align="r")
        y += 14
    y = _totals(p, y + 12, d, 12, 214, us, dict(subtotal="SUBTOTAL", discount="DISCOUNT", tax="TAX {r}%", shipping="DELIVERY FEE", total="TOTAL"), 8, 13)
    p.t(12, y + 18, "VISA ending 4242", 8)
    p.t(214, y + 18, "$" + us(d.total), 8, align="r")
    p.t(113, y + 40, "Thank you for shopping with us", 8, align="c")
    return p.done()


def order(d: Doc) -> bytes:
    p, m = Pen(), lambda v: us(v, "$")
    p.t(50, 55, d.buyer, 14, True)
    p.t(560, 55, "PURCHASE ORDER", 18, True, "r")
    d.po = d.due = None
    p.t(400, 85, "PO Number:")
    p.t(560, 85, d.number, align="r")
    p.t(400, 100, "Date:")
    p.t(560, 100, d.issued.isoformat(), align="r")
    p.t(400, 115, "Payment Terms:")
    p.t(560, 115, d.terms, align="r")
    p.t(50, 120, "Vendor:", 10, True)
    p.t(50, 134, d.vendor)
    p.t(50, 147, "PO Box 88, Reno, NV 89501", 9)
    p.t(260, 120, "Ship To:", 10, True)
    p.t(260, 134, d.buyer)
    y = 200
    for x, s, a in ((50, "Item #", "l"), (110, "Description", "l"), (380, "Quantity", "r"), (470, "Unit Cost", "r"), (560, "Line Total", "r")):
        p.t(x, y, s, 9, True, a)
    for i, (n, qty, price, amt) in enumerate(d.items, 1):
        y += 17
        p.t(50, y, f"SKU{i:03d}", 9)
        p.t(110, y, n)
        p.t(380, y, _qty(qty), align="r")
        p.t(470, y, us(price), align="r")
        p.t(560, y, us(amt), align="r")
    _totals(p, y + 30, d, 400, 560, m, dict(subtotal="Subtotal", discount="Discount", tax="Tax", shipping="Freight", total="Order Total"))
    p.t(50, 740, "Authorized by: J. Rivera", 9)
    return p.done()


def paged(d: Doc) -> bytes:
    """Credit note whose table runs over several pages, with the header repeated."""
    p, m, n = Pen(A4), lambda v: us(v, "£"), 0
    pages = [d.items[i:i + 28] for i in range(0, len(d.items), 28)]
    d.due, d.po, d.terms = None, None, None
    for k, chunk in enumerate(pages, 1):
        p.t(50, 50, d.vendor, 14, True)
        if k == 1:
            p.t(545, 50, "CREDIT NOTE", 16, True, "r")
            p.t(545, 72, f"Credit Note No: {d.number}", align="r")
            p.t(545, 86, f"Date: {d.issued.strftime('%d %b %Y')}", align="r")
            p.t(50, 100, "Customer:", 9, True)
            p.t(50, 112, d.buyer)
        y = 150
        for x, s, a in ((50, "Description", "l"), (350, "Qty", "r"), (440, "Rate", "r"), (545, "Amount", "r")):
            p.t(x, y, s, 9, True, a)
        for name, qty, price, amt in chunk:
            y += 18
            n += 1
            p.t(50, y, name)
            p.t(350, y, _qty(qty), align="r")
            p.t(440, y, us(price), align="r")
            p.t(545, y, us(amt), align="r")
        p.t(545, 815, f"Page {k} of {len(pages)}", 8, align="r")
        if k < len(pages):
            p.c.showPage()
    _totals(p, y + 30, d, 380, 545, m, dict(subtotal="Subtotal", discount="Discount", tax="VAT @ {r}%", shipping="Carriage", total="Total credit"))
    return p.done()


# --- HELDOUT -------------------------------------------------------------------------------------

def sidebar(d: Doc) -> bytes:
    """Logo-style name on the right, details stacked in a left column, labels without colons."""
    p, m = Pen(), lambda v: us(v, "$")
    p.t(562, 58, d.vendor, 18, True, "r")
    p.t(562, 74, f"2201 Quarry Lane, Denver, CO 80202 | www.{d.domain}", 8, align="r")
    p.t(50, 58, "Tax Invoice", 12)
    y = 110
    for a, b in (("Invoice #", d.number), ("Issued", d.issued.strftime("%d %b %Y")), ("Payment due", d.due.strftime("%d %b %Y")),
                 ("Purchase order", d.po), ("Payment terms", d.terms), ("Billed to", d.buyer)):
        p.t(50, y, a, 8)
        p.t(50, y + 12, b, 10, True)
        y += 30
    y = 110
    for x, s, a in ((200, "Service", "l"), (420, "Hours", "r"), (490, "Rate", "r"), (562, "Total", "r")):
        p.t(x, y, s, 9, True, a)
    for n, qty, price, amt in d.items:
        y += 22
        p.t(200, y, n)
        p.t(420, y, _qty(qty), align="r")
        p.t(490, y, us(price), align="r")
        p.t(562, y, us(amt), align="r")
    _totals(p, max(y + 34, 330), d, 380, 562, m, dict(subtotal="Sub-total", discount="Less discount", tax="Tax {r}%", shipping="Freight", total="Amount due"))
    return p.done()


def britain(d: Doc) -> bytes:
    """UK style: numeric dates, VAT, centred header, amounts without symbols and the currency stated once."""
    p = Pen(A4)
    p.t(297, 50, d.vendor.upper(), 15, True, "c")
    p.t(297, 65, "Unit 4 Canal Yard, Leeds LS1 4DY   VAT No. GB 123 4567 89", 8, align="c")
    p.t(297, 95, "INVOICE", 13, True, "c")
    d.absent |= {"payment_terms"}
    p.t(50, 125, "Invoice to:")
    p.t(50, 139, d.buyer)
    for i, (a, b) in enumerate((("Inv No.", d.number), ("Date", d.issued.strftime("%d/%m/%Y")), ("Pay by", d.due.strftime("%d/%m/%Y")), ("Your PO No.", d.po))):
        p.t(400, 125 + 14 * i, a, 9)
        p.t(470, 125 + 14 * i, b, 9)
    y = 210
    for x, s, a in ((50, "Qty", "l"), (90, "Details", "l"), (440, "Unit price", "r"), (545, "Net (GBP)", "r")):
        p.t(x, y, s, 9, True, a)
    p.t(545, y - 14, "Amount", 9, True, "r")
    for n, qty, price, amt in d.items:
        y += 16
        p.t(50, y, _qty(qty))
        p.t(90, y, n)
        p.t(440, y, us(price), align="r")
        p.t(545, y, us(amt), align="r")
    _totals(p, y + 30, d, 390, 545, us, dict(subtotal="Total excl. VAT", discount="Discount", tax="VAT at {r}%", shipping="Carriage", total="Total incl. VAT"))
    return p.done()


def ledger(d: Doc) -> bytes:
    """Boxed header cells with the value under each label, and a tax column in the item table."""
    p, m = Pen(), lambda v: us(v, "$")
    p.t(50, 50, "From", 8)
    p.t(50, 63, d.vendor, 11, True)
    p.t(50, 76, "Bay 7, 30 Dock Street, Seattle, WA 98104", 8)
    p.t(300, 50, "Bill to", 8)
    p.t(300, 63, d.buyer, 11, True)
    p.t(562, 50, "INVOICE", 16, True, "r")
    for i, (a, b) in enumerate((("INVOICE NO", d.number), ("DATE OF ISSUE", d.issued.strftime("%m/%d/%Y")), ("DATE DUE", d.due.strftime("%m/%d/%Y")),
                                ("P.O. NUMBER", d.po), ("TERMS", d.terms))):
        p.c.rect(50 + i * 102, p.h - 135, 102, 30)
        p.t(54 + i * 102, 114, a, 7)
        p.t(54 + i * 102, 129, b, 10)
    y = 170
    for x, s, a in ((54, "Product", "l"), (330, "Units", "r"), (400, "Price", "r"), (470, "Tax", "r"), (558, "Line total", "r")):
        p.t(x, y, s, 9, True, a)
    for n, qty, price, amt in d.items:
        y += 18
        p.t(54, y, n)
        p.t(330, y, _qty(qty), align="r")
        p.t(400, y, m(price), align="r")
        p.t(470, y, f"{_qty(d.rate)}%", align="r")
        p.t(558, y, m(amt), align="r")
    _totals(p, y + 36, d, 400, 558, m, dict(subtotal="Subtotal", discount="Promotional discount", tax="Tax", shipping="Shipping & handling", total="Balance due"))
    p.t(50, 740, f"Questions? accounts@{d.domain}", 8)
    return p.done()


def canada(d: Doc) -> bytes:
    """Two tax lines (GST and PST) and a 'Remit to' block at the foot."""
    p, m = Pen(), lambda v: us(v, "$")
    pst = q((d.subtotal - d.discount) * D("0.07"))
    gst, d.tax, d.total = d.tax, d.tax + pst, d.total + pst
    d.absent |= {"po_number", "payment_terms"}
    p.t(50, 60, d.vendor, 15, True)
    p.t(50, 75, "1450 Seymour St, Vancouver, BC V6B 3N5 Canada", 8)
    p.t(560, 60, f"Invoice {d.number}", 14, True, "r")
    p.t(560, 78, f"Issued on {d.issued.isoformat()}", 9, align="r")
    p.t(560, 90, f"Due by {d.due.isoformat()}", 9, align="r")
    p.t(50, 120, f"Customer: {d.buyer}")
    y = 160
    for x, s, a in ((50, "Item", "l"), (360, "Quantity", "r"), (460, "Unit cost", "r"), (560, "Amount", "r")):
        p.t(x, y, s, 9, True, a)
    for n, qty, price, amt in d.items:
        y += 18
        p.t(50, y, n)
        p.t(360, y, _qty(qty), align="r")
        p.t(460, y, us(price), align="r")
        p.t(560, y, us(amt), align="r")
    y += 32
    for a, v in [("Subtotal", d.subtotal)] + ([("Discount", -d.discount)] if d.discount else []) + [("GST 5%", gst), ("PST 7%", pst)] + (
            [("Shipping", d.shipping)] if d.shipping else []):
        p.t(400, y, a)
        p.t(560, y, us(v), align="r")
        y += 15
    p.t(400, y + 3, "Total (CAD)", 12, True)
    p.t(560, y + 3, m(d.total), 12, True, "r")
    p.t(50, 720, f"Remit to: {d.vendor}, 1450 Seymour St, Vancouver", 9)
    return p.done()


def diner(d: Doc) -> bytes:
    p, y = Pen((240, 430 + 14 * len(d.items))), 30
    p.t(120, y, d.vendor, 12, True, "c")
    p.t(120, y + 12, "61 Ferry Lane, Portland, OR 97209", 7, align="c")
    d.due = d.po = d.terms = None
    p.t(14, y + 34, f"Order No. {d.number}", 8)
    p.t(14, y + 46, f"Date: {d.issued.strftime('%b %d, %Y')}  Time: 7:14 PM", 8)
    p.t(14, y + 66, "QTY", 8, True)
    p.t(44, y + 66, "ITEM", 8, True)
    p.t(226, y + 66, "AMOUNT", 8, True, "r")
    y += 80
    for n, qty, _, amt in d.items:
        p.t(14, y, _qty(qty), 8)
        p.t(44, y, n, 8)
        p.t(226, y, us(amt, "$"), 8, align="r")
        y += 14
    y = _totals(p, y + 12, d, 90, 226, lambda v: us(v, "$"), dict(subtotal="Sub Total", discount="Coupon", tax="Sales tax", shipping="Delivery charge", total="Grand Total"), 8, 13)
    p.t(14, y + 20, "Mastercard **** 1881   APPROVED", 8)
    p.t(120, y + 40, "RECEIPT - Please keep for your records", 7, align="c")
    return p.done()


def buying(d: Doc) -> bytes:
    p, m = Pen(A4), lambda v: us(v, "£")
    d.po, d.due = None, None
    p.t(50, 50, "Purchase Order", 18, True)
    p.t(545, 50, d.buyer, 12, True, "r")
    p.t(50, 80, f"Order number: {d.number}")
    p.t(50, 94, f"Order date: {d.issued.strftime('%d %B %Y')}")
    p.t(50, 108, f"Terms: {d.terms}")
    p.t(50, 140, f"Supplier: {d.vendor}")
    p.t(300, 140, f"Deliver to: {d.buyer}")
    y = 180
    for x, s, a in ((50, "Article", "l"), (340, "Qty", "r"), (440, "Price each", "r"), (545, "Net value", "r")):
        p.t(x, y, s, 9, True, a)
    for n, qty, price, amt in d.items:
        y += 18
        p.t(50, y, n)
        p.t(340, y, _qty(qty), align="r")
        p.t(440, y, us(price), align="r")
        p.t(545, y, us(amt), align="r")
    _totals(p, y + 30, d, 380, 545, m, dict(subtotal="Net total", discount="Discount", tax="VAT", shipping="Delivery cost", total="Grand total"))
    return p.done()


# --- BLIND: added after the rules were tuned on both sets above, and never tuned against ----------

def stacked(d: Doc) -> bytes:
    """Amount due shown large at the top, totals at the left, long month names, 'Bill from' heading."""
    p, m = Pen(A4), lambda v: us(v, "€")
    d.absent |= {"po_number"}
    p.t(50, 55, f"Invoice from {d.vendor}", 15, True)
    p.t(50, 78, f"{m(d.total)} due {d.issued.strftime('%B')} {d.due.year}" if d.due.month == d.issued.month else f"{m(d.total)}", 12)
    p.t(50, 110, "Invoice ref", 8)
    p.t(150, 110, d.number, 9)
    p.t(50, 124, "Date of issue", 8)
    p.t(150, 124, d.issued.strftime("%-d %B %Y"), 9)
    p.t(50, 138, "Date due", 8)
    p.t(150, 138, d.due.strftime("%-d %B %Y"), 9)
    p.t(50, 152, "Terms", 8)
    p.t(150, 152, d.terms, 9)
    p.t(330, 110, "Bill to", 8)
    p.t(330, 122, d.buyer, 9)
    y = 190
    for x, s, a in ((50, "Description", "l"), (350, "Qty", "r"), (450, "Unit price", "r"), (545, "Amount", "r")):
        p.t(x, y, s, 8, False, a)
    for n, qty, price, amt in d.items:
        y += 20
        p.t(50, y, n, 9)
        p.t(350, y, _qty(qty), 9, align="r")
        p.t(450, y, m(price), 9, align="r")
        p.t(545, y, m(amt), 9, align="r")
    _totals(p, y + 30, d, 300, 545, m, dict(subtotal="Subtotal", discount="Discount (5%)", tax="VAT ({r}% on {{}})".replace("{{}}", m(d.subtotal - d.discount)),
                                            shipping="Shipping", total="Total"), 9)
    return p.done()


def workshop(d: Doc) -> bytes:
    """Job invoice: item codes, wrapped descriptions, a deposit already paid."""
    p = Pen()
    d.absent |= {"payment_terms"}
    p.t(50, 48, d.vendor, 14, True)
    p.t(50, 62, "PO Box 1190, Tulsa, OK 74103   (555) 014-7788", 8)
    p.t(560, 48, "Invoice", 14, align="r")
    p.t(560, 64, f"No. {d.number}", 10, align="r")
    p.t(50, 100, f"Date: {d.issued.strftime('%m/%d/%y')}")
    p.t(50, 114, f"Due: {d.due.strftime('%m/%d/%y')}")
    p.t(50, 128, f"Customer PO: {d.po}")
    p.t(300, 100, "Sold to")
    p.t(300, 114, d.buyer)
    y = 170
    for x, s, a in ((50, "Code", "l"), (110, "Description", "l"), (380, "Qty", "r"), (460, "Each", "r"), (560, "Extended", "r")):
        p.t(x, y, s, 9, True, a)
    for i, (n, qty, price, amt) in enumerate(d.items):
        y += 20
        p.t(50, y, f"A-{100 + i}", 9)
        p.t(110, y, n, 9)
        p.t(380, y, _qty(qty), 9, align="r")
        p.t(460, y, us(price), 9, align="r")
        p.t(560, y, us(amt), 9, align="r")
        if i % 2:
            y += 11
            p.t(110, y, "supplied and fitted on site", 8)
    y = _totals(p, y + 34, d, 400, 560, lambda v: us(v, "$"), dict(subtotal="Subtotal", discount="Discount", tax="Sales tax", shipping="Shipping", total="Invoice total"))
    paid = q(d.total / 4)
    p.t(400, y + 18, "Less deposit paid")
    p.t(560, y + 18, us(-paid, "$"), align="r")
    p.t(400, y + 34, "Balance due", 11, True)
    p.t(560, y + 34, us(d.total - paid, "$"), 11, True, "r")
    return p.done()


def kiosk(d: Doc) -> bytes:
    p, y = Pen((200, 400 + 12 * len(d.items))), 24
    d.due = d.po = d.terms = None
    p.t(100, y, d.vendor.upper(), 9, True, "c")
    p.t(100, y + 11, "VAT 987 6543 21", 7, align="c")
    p.t(100, y + 26, "SALES RECEIPT", 9, align="c")
    p.t(10, y + 42, f"Transaction no {d.number}", 7)
    p.t(10, y + 52, d.issued.strftime("%d-%b-%Y %H:%M").replace("00:00", "09:41"), 7)
    y += 70
    for n, qty, _, amt in d.items:
        p.t(10, y, n, 7)
        p.t(140, y, f"x{_qty(qty)}", 7, align="r")
        p.t(190, y, us(amt), 7, align="r")
        y += 12
    y = _totals(p, y + 10, d, 10, 190, lambda v: us(v, "£"), dict(subtotal="Subtotal", discount="Discount", tax="VAT {r}%", shipping="Delivery fee", total="Total to pay"), 7, 11)
    p.t(10, y + 16, "Cash tendered", 7)
    p.t(190, y + 16, us(d.total + 5, "£"), 7, align="r")
    p.t(10, y + 26, "Change due", 7)
    p.t(190, y + 26, "£5.00", 7, align="r")
    return p.done()


def requisition(d: Doc) -> bytes:
    p = Pen()
    d.po = d.due = None
    d.absent |= {"payment_terms"}
    p.t(306, 45, "PURCHASE ORDER", 15, True, "c")
    p.t(50, 75, d.buyer, 11, True)
    p.t(50, 88, "15 College Avenue, Madison, WI 53703", 8)
    p.t(420, 75, f"P.O. # {d.number}")
    p.t(420, 89, f"Order Date {d.issued.strftime('%b %d, %Y')}")
    p.t(50, 125, "VENDOR", 9, True)
    p.t(50, 138, d.vendor)
    p.t(300, 125, "SHIP TO", 9, True)
    p.t(300, 138, d.buyer)
    y = 185
    for x, s, a in ((50, "QTY", "l"), (100, "ITEM DESCRIPTION", "l"), (460, "UNIT PRICE", "r"), (560, "TOTAL", "r")):
        p.t(x, y, s, 8, True, a)
    for n, qty, price, amt in d.items:
        y += 17
        p.t(50, y, _qty(qty), 9)
        p.t(100, y, n, 9)
        p.t(460, y, us(price), 9, align="r")
        p.t(560, y, us(amt), 9, align="r")
    _totals(p, y + 30, d, 420, 560, lambda v: us(v, "$"), dict(subtotal="SUBTOTAL", discount="DISCOUNT", tax="TAX", shipping="SHIPPING", total="TOTAL"), 9)
    return p.done()


Layout = tuple[Callable[[Doc], bytes], str, str]
DEV: list[Layout] = [(classic, "invoice", "USD"), (euro, "invoice", "EUR"), (till, "receipt", "USD"), (order, "purchase_order", "USD"),
                     (paged, "credit_note", "GBP")]
HELDOUT: list[Layout] = [(sidebar, "invoice", "USD"), (britain, "invoice", "GBP"), (ledger, "invoice", "USD"), (canada, "invoice", "CAD"),
                         (diner, "receipt", "USD"), (buying, "purchase_order", "GBP")]
BLIND: list[Layout] = [(stacked, "invoice", "EUR"), (workshop, "invoice", "USD"), (kiosk, "receipt", "GBP"),
                       (requisition, "purchase_order", "USD")]


def scan(pdf: bytes, rng: random.Random, dpi: int = 200) -> bytes:
    """A poor office scan: slight tilt, soft focus, grey paper, speckle and heavy JPEG compression."""
    img = pdfium.PdfDocument(pdf)[0].render(scale=dpi / 72).to_pil().convert("L")
    img = img.rotate(rng.uniform(-1.2, 1.2), expand=True, fillcolor=255, resample=Image.Resampling.BICUBIC)
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.4, 0.9)))
    img = Image.blend(img, Image.effect_noise(img.size, 60), 0.12).point(lambda v: int(20 + v * 0.88))
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=rng.randint(40, 60))
    return out.getvalue()


def build(split: str, per_layout: int, seed: int = 7):
    """Yield (name, mime, bytes, Doc, scanned) for a split."""
    for layout, kind, currency in {"dev": DEV, "heldout": HELDOUT, "blind": BLIND}[split]:
        rng = random.Random(f"{seed}:{split}:{layout.__name__}")
        for i in range(per_layout):
            d = make(rng, kind, currency, lines=rng.randint(30, 70) if layout is paged else None)
            pdf = layout(d)
            yield f"{layout.__name__}-{i}", "application/pdf", pdf, d, False
            if layout is not paged:
                yield f"{layout.__name__}-{i}-scan", "image/jpeg", scan(pdf, rng), d, True
