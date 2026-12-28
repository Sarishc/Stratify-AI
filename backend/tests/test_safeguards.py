"""What must send a document to a person. Each case is a way a wrong amount could otherwise look finished."""
import io
from decimal import Decimal

import pypdfium2 as pdfium
import pytest
from reportlab.pdfgen.canvas import Canvas

from app.extraction import embedded, engine
from app.extraction.types import Field, Item
from app.extraction.validate import check, term_days


def page(*rows, extra=None) -> bytes:
    """A small invoice. Each row is (x, y, text)."""
    c = Canvas(out := io.BytesIO(), (595, 842))
    c.setFont("Helvetica", 11)
    for x, y, text in rows:
        c.drawString(x, y, text)
    if extra:
        extra(c)
    c.save()
    return out.getvalue()


HEAD = [(50, 790, "Harbour Supplies Ltd"), (50, 770, "INVOICE"), (50, 750, "Invoice No: HS-20418"), (50, 735, "Invoice date: 14 March 2026"),
        (50, 720, "Due date: 13 April 2026"), (50, 705, "Terms: Net 30"),
        (330, 720, "Bill to:"), (330, 705, "Northgate Cafe")]
LINES = [(50, 660, "Description"), (300, 660, "Qty"), (380, 660, "Unit price"), (480, 660, "Amount"),
         (50, 640, "Printer paper"), (300, 640, "10"), (380, 640, "$5.00"), (480, 640, "$50.00"),
         (50, 620, "Desk lamp"), (300, 620, "2"), (380, 620, "$25.00"), (480, 620, "$50.00")]
SUMS = [(380, 580, "Subtotal"), (480, 580, "$100.00"), (380, 560, "Sales tax 8%"), (480, 560, "$8.00"), (380, 540, "Total USD"), (480, 540, "$108.00")]


def codes(data: bytes, mime="application/pdf") -> set[str]:
    out = engine.run(data, mime)
    return {n.code for n in (*out.notes, *out.checks)}


def swap(rows, old, new):
    return [(x, y, new if t == old else t) for x, y, t in rows]


def test_a_plain_invoice_still_passes():
    out = engine.run(page(*HEAD, *LINES, *SUMS), "application/pdf")
    assert engine.is_clean(out, 0.85), (out.notes, out.checks, out.fields)
    assert {k: out.fields[k].value for k in ("invoice_number", "total", "tax", "currency")} == {
        "invoice_number": "HS-20418", "total": "108.00", "tax": "8.00", "currency": "USD"}


@pytest.mark.parametrize("label", ["Order No: SO-99120", "Our reference: SO-99120", "No: SO-99120"])
def test_another_number_never_passes_as_the_invoice_number(label):
    out = engine.run(page(*swap(HEAD, "Invoice No: HS-20418", label), *LINES, *SUMS), "application/pdf")
    number = out.fields.get("invoice_number")
    assert not engine.is_clean(out, 0.85) and (number is None or number.confidence <= 0.6)


def test_text_hidden_behind_the_page_is_noticed():
    """The page shows $108.00. The text a computer reads says $1.08."""
    def cover(c):
        c.setFillColorRGB(1, 1, 1)
        c.rect(476, 535, 90, 16, stroke=0, fill=1)
        c.setFillColorRGB(0, 0, 0)
        p = c.beginPath()  # drawn as lines, so only a person or a picture reader sees it
        for x0, y0, x1, y1 in ((482, 538, 482, 548), (487, 538, 493, 538), (493, 538, 493, 548), (493, 548, 487, 548), (487, 548, 487, 538)):
            p.moveTo(x0, y0)
            p.lineTo(x1, y1)
        c.drawPath(p)
    out = engine.run(page(*HEAD, *LINES, *SUMS, extra=cover), "application/pdf")
    assert any(n.code == "second_look" and n.field == "total" for n in out.notes) and out.fields["total"].confidence <= 0.5


def test_tax_included_without_an_amount_is_asked_about():
    rows = [(380, 580, "Total USD"), (480, 580, "$100.00"), (50, 540, "All prices include 20% VAT.")]
    assert "tax_not_read" in codes(page(*HEAD, *LINES, *rows))


def test_a_total_nothing_confirms_is_asked_about():
    assert "unproven_total" in codes(page(*HEAD, (380, 540, "Total USD"), (480, 540, "$108.00")))


def fields(**values):
    return {k: Field(v, 0.95, 1, [0.1 * i, 0.1, 0.1 * i + 0.05, 0.12], k) for i, (k, v) in enumerate(values.items())}


def found(f, items=(), kind="invoice"):
    return {n.code for n in check(kind, f, list(items)).notes}


def test_one_printed_number_does_not_prove_itself():
    f = fields(total="496.00", subtotal="496.00")
    assert "unproven_total" not in found(f)
    f["subtotal"].bbox = f["total"].bbox
    assert "unproven_total" in found(f) and not check("invoice", f, []).reconciled


def test_a_rate_beside_zero_tax():
    f = fields(total="100.00", subtotal="100.00", tax="0.00")
    f["tax"].source_text = "VAT 0% 0.00"
    assert "untaxed" not in found(f)
    f["tax"].source_text = "VAT 23% 0.00"
    assert "untaxed" in found(f)


@pytest.mark.parametrize(("terms", "days"), [("Net 30", 30), ("14 days", 14), ("2% 10 net 45", 45), ("Due upon receipt", 0),
                                             ("30 days end of month", None), ("Prepaid", None), (None, None)])
def test_term_days(terms, days):
    assert term_days(terms) == days


def test_terms_and_due_date_must_agree():
    good = fields(issue_date="2026-03-14", due_date="2026-04-13", payment_terms="Net 30")
    assert "terms_mismatch" not in found(good)
    good["due_date"].value = "2026-04-18"
    assert "terms_mismatch" in found(good)


def test_the_same_number_for_invoice_and_order():
    assert "same_number" in found(fields(invoice_number="PO-771", po_number="PO 771"))


def test_amounts_are_exact():
    """0.1 + 0.2 is 0.3 here, and a cent too much is a mismatch, whatever the size of the amounts."""
    ok = fields(subtotal="90071992547409.91", tax="0.10", total="90071992547410.01")
    assert "total_mismatch" not in found(ok)
    ok["total"].value = "90071992547410.03"
    assert "total_mismatch" in found(ok)
    assert "line_math" not in found({}, [Item("a", "3", "0.10", "0.30", 1)])


# --- e-invoices ------------------------------------------------------------------------------------

XML = """<?xml version="1.0"?><rsm:CrossIndustryInvoice xmlns:rsm="urn:r" xmlns:ram="urn:a" xmlns:udt="urn:u">
<rsm:ExchangedDocument><ram:ID>{number}</ram:ID><ram:IssueDateTime><udt:DateTimeString format="102">20260314</udt:DateTimeString></ram:IssueDateTime></rsm:ExchangedDocument>
<rsm:T><ram:InvoiceCurrencyCode>USD</ram:InvoiceCurrencyCode><ram:GrandTotalAmount>{total}</ram:GrandTotalAmount></rsm:T></rsm:CrossIndustryInvoice>"""


def with_xml(xml: str) -> bytes:
    doc = pdfium.PdfDocument(page(*HEAD, *LINES, *SUMS))
    doc.new_attachment("factur-x.xml").set_data(xml.encode())
    doc.save(out := io.BytesIO())
    doc.close()
    return out.getvalue()


def test_stored_data_that_agrees_changes_nothing():
    data = with_xml(XML.format(number="HS-20418", total="108.0"))
    assert embedded.values(data) == {"invoice_number": "HS-20418", "currency": "USD", "issue_date": "2026-03-14", "total": "108.0"}
    assert engine.is_clean(engine.run(data, "application/pdf"), 0.85)


def test_stored_data_that_differs_is_shown_and_the_page_wins():
    out = engine.run(with_xml(XML.format(number="HS-20418", total="1080.00")), "application/pdf")
    assert Decimal(out.fields["total"].value) == 108 and any(n.code == "embedded_data" for n in out.notes) and not engine.is_clean(out, 0.85)


@pytest.mark.parametrize("xml", ["<broken", "", '<!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;&a;</x>', '<!DOCTYPE x SYSTEM "file:///etc/passwd"><x/>'])
def test_hostile_stored_data_is_ignored(xml):
    data = with_xml(xml)
    assert embedded.values(data) == {} and engine.is_clean(engine.run(data, "application/pdf"), 0.85)


# --- in the product --------------------------------------------------------------------------------

def test_a_finding_survives_an_unrelated_edit(owner):
    data = page(*HEAD, *LINES, (380, 580, "Total USD"), (480, 580, "$100.00"), (50, 540, "All prices include 20% VAT."))
    doc = owner.add(data)
    assert doc["status"] == "needs_review" and "tax_not_read" in {i["code"] for i in doc["issues"]}
    after = owner.call("PATCH", f"/documents/{doc['id']}", json={"version": doc["version"], "fields": {"po_number": "PO-1"}}).json()
    assert "tax_not_read" in {i["code"] for i in after["issues"]} and after["status"] == "needs_review"


def test_a_photographed_receipt_always_goes_to_a_person(owner):
    c = Canvas(out := io.BytesIO(), (300, 420))
    c.setFont("Helvetica", 13)
    for y, text in ((390, "Corner Market Ltd"), (370, "RECEIPT"), (350, "Date: 14 March 2026"), (320, "Coffee            4.00"), (300, "Bread             3.00"),
                    (270, "TOTAL USD   $7.00")):
        c.drawString(40, y, text)
    c.save()
    pdf = pdfium.PdfDocument(out.getvalue())
    pdf[0].render(scale=3).to_pil().convert("RGB").save(png := io.BytesIO(), "PNG")
    pdf.close()
    doc = owner.add(png.getvalue(), "receipt.png")
    assert doc["doc_type"] == "receipt" and doc["status"] == "needs_review" and "photographed_receipt" in {i["code"] for i in doc["issues"]}


def test_nobody_can_lower_the_bar(owner):
    assert owner.call("PATCH", "/organization", json={"review_threshold": "0.60"}).status_code == 422
    assert owner.call("PATCH", "/organization", json={"review_threshold": "0.95"}).status_code == 200


# --- found by looking at documents made by others ---------------------------------------------------

def test_reading_a_page_still_works_after_a_second_look():
    """The text engine remembers its last settings, so a look at one line once broke the next whole page."""
    pdf = pdfium.PdfDocument(page(*HEAD, *LINES, *SUMS))
    pdf[0].render(scale=2.5).to_pil().convert("RGB").save(png := io.BytesIO(), "PNG")
    pdf.close()
    first, second = (engine.run(png.getvalue(), "image/png") for _ in range(2))
    assert first.fields["total"].value == second.fields["total"].value == "108.00"


def test_a_totals_label_in_the_second_column_ends_the_table():
    rows = [(50, 580, "PAYMENT DETAILS"), (50, 560, "IBAN on request"), *SUMS]
    out = engine.run(page(*HEAD, *LINES, *rows), "application/pdf")
    assert [i.amount for i in out.items] == ["50.00", "50.00"] and out.fields["subtotal"].value == "100.00"


def test_a_rate_with_three_decimals_is_read_whole():
    rows = [(380, 580, "Subtotal"), (480, 580, "$1,000.00"), (380, 560, "Sales tax (8.875%)"), (480, 560, "$88.75"), (380, 540, "Total USD"), (480, 540, "$1,088.75")]
    assert "tax_rate_mismatch" not in codes(page(*HEAD, *rows))


def test_a_heading_in_spaced_letters_is_not_the_supplier():
    out = engine.run(page((50, 810, "I N VOIC E"), *swap(HEAD, "INVOICE", "12 Quay Street"), *LINES, *SUMS), "application/pdf")
    assert out.fields["vendor_name"].value == "Harbour Supplies Ltd"


def test_no_customer_named_means_the_supplier_is_a_guess():
    plain = [r for r in swap(HEAD, "Harbour Supplies Ltd", "Wilson Brandt") if r[0] != 330]
    assert engine.run(page(*plain, *LINES, *SUMS), "application/pdf").fields["vendor_name"].confidence < 0.85


def test_german_number_and_date_in_one_phrase():
    rows = [(50, 800, "Version 2.7 vom 06.05.2026"), (50, 780, "Teilrechnung Hof (412) Nr. 480317 vom 06.06.2025"), (50, 760, "Nettobetrag 100,00 EUR"),
            (50, 740, "MwSt 19% 19,00 EUR"), (50, 720, "Gesamtbetrag 119,00 EUR")]
    f = engine.run(page(*rows), "application/pdf").fields
    assert (f["invoice_number"].value, f["issue_date"].value, f["total"].value) == ("480317", "2025-06-06", "119.00")


def test_one_of_several_unlabelled_dates_is_not_trusted():
    rows = [*[r for r in HEAD if "date" not in r[2].lower()], (300, 790, "14 March 2026"), (300, 770, "2 April 2026")]
    f = engine.run(page(*rows, *LINES, *SUMS), "application/pdf").fields
    assert "issue_date" not in f or f["issue_date"].confidence < 0.85
