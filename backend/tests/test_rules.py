"""Rules learned from other people's documents (evals/external.py). Each case is a layout, written here from scratch."""
from decimal import Decimal

import pytest

from app.extraction import engine, parse
from app.extraction.types import Page, Word


def page(text: str, ocr: bool = False, number: int = 1) -> Page:
    """Lines of text as a page. Three spaces or more start a new column."""
    words = []
    for row, line in enumerate(text.strip("\n").splitlines()):
        x = 0.0
        for col, cell in enumerate(line.strip().split("   ")):
            x = max(x + 40, col * 160.0) if col else 0.0
            for token in cell.split():
                words.append(Word(token, x, row * 20.0, x + 6 * len(token), row * 20.0 + 10, 0.99))
                x += 6 * len(token) + 4
    return Page(number, 700, 1000, words, ocr=ocr)


def read(text: str, ocr: bool = False):
    out = engine.from_pages([page(text, ocr)], "ocr" if ocr else "text")
    return out, {k: f.value for k, f in out.fields.items()}, {n.code for n in (*out.notes, *out.checks)}


@pytest.mark.parametrize(("text", "amounts"), [
    ("R9 786.47", ["9786.47"]), ("R 37 501,09", ["37501.09"]), ("N$9 088.78", ["9088.78"]), ("RM8.20", ["8.20"]), ("6, 76", ["6.76"]),
    ("3.990", ["3990"]), ("Rp.39.000", ["39000"]), ("1'940.80", ["1940.80"])])
def test_amounts(text, amounts):
    assert [str(v) for v, *_ in parse.money(text, parse.decimal_mark(text))] == amounts


INVOICE = """
Blouberg Lamp & Paper (Pty) Ltd   TAX INVOICE
7 Vissershok Lane Parow   Invoice No:   INV-2041
accounts@blouberglamp.co.za   Date:   04/07/2025
Description   Qty   Unit Price   Amount
Work lamp   4   100,00   400,00
Copy paper   2   300,00   600,00
Subtotal   R 1 000,00
VAT 15%   R {tax}
TOTAL   R {total}
"""


def test_south_african_invoice():
    out, got, found = read(INVOICE.format(tax="150,00", total="1 150,00"))
    assert got == {"vendor_name": "Blouberg Lamp & Paper (Pty) Ltd", "invoice_number": "INV-2041", "issue_date": "2025-07-04",
                   "currency": "ZAR", "subtotal": "1000.00", "tax": "150.00", "total": "1150.00"}
    assert not found and engine.is_clean(out, 0.85)


def test_tax_that_contradicts_the_printed_rate():
    _, got, found = read(INVOICE.format(tax="100,00", total="1 100,00"))  # adds up, but 15% of 1000 is 150
    assert got["tax"] == "100.00" and found == {"tax_rate_mismatch"}


RECEIPT = """
SINAR JAYA TRADING SDN BHD
18 Jalan Tampoi, 81200 Johor Bahru
TAX INVOICE No: A-10442
Date: 03/06/2017
Milk   10.62
Bread   5.30
Total Incl GST   15.92
Rounding   -0.02
Nett Total   15.90
Cash   20.00
Change   4.10
GST Summary   Amount(RM)   Tax(RM)
SR 6%   15.02   0.90
Total   15.02   0.90
"""


def test_receipt_total_is_what_was_paid_and_the_tax_table_is_not_a_total():
    out, got, _ = read(RECEIPT, ocr=True)
    assert out.doc_type == "receipt"
    assert (got["total"], got["tax"], got["issue_date"], got["currency"]) == ("15.90", "0.90", "2017-06-03", "MYR")


def test_a_currency_that_is_not_printed_is_only_suggested():
    out, got, found = read(RECEIPT.replace("(RM)", ""), ocr=True)
    assert got["currency"] == "MYR" and out.fields["currency"].confidence <= 0.6
    assert not engine.is_clean(out, 0.85)


def test_portuguese_receipt():
    _, got, _ = read("""
PADARIA DO LARGO, LDA
Rua do Sol 12, Lisboa
Contribuinte Nr: 500100200
Fatura Simplificada FS 102/27276
Data: 25-04-2019
Bolo   6,40
Total a pagar   6,40
Taxa   Base   IVA   Total
13,00%   5,66   0,74   6,40
Processado por programa certificado n. 71/AT
""")
    assert got["vendor_name"] == "PADARIA DO LARGO, LDA" and got["invoice_number"] == "FS 102/27276"
    assert (got["issue_date"], got["total"], got["tax"], got["subtotal"]) == ("2019-04-25", "6.40", "0.74", "5.66")


def test_what_is_printed_but_not_understood_is_reported():
    _, got, found = read("""
Wonder Works AG Invoice No:   INV-7
4 High Street Date:   7 April 2026
1204 Geneva Due:   on the third Friday, 21th
Description   Qty   Unit Price   Amount
Audit   1   100.00   100.00
The subtotal including VAT is 120.00 EUR.
The total amount due is 100.00 EUR.
""")
    assert got["vendor_name"] == "Wonder Works AG" and "due_date" not in got
    assert "gross_mismatch" in found


def test_two_invoices_in_one_file():
    pages = [page(INVOICE.format(tax="150,00", total="1 150,00").replace("INV-2041", f"INV-{n}"), number=n) for n in (1, 2)]
    out = engine.from_pages(pages, "text")
    assert "several_documents" in {n.code for n in out.notes}


def test_a_logo_on_a_scan_is_not_trusted_as_the_supplier():
    out, got, _ = read("BaskinnBRobins\nDate: 25/12/2018\nCone   4.00\nTotal   $4.00\n" * 1, ocr=True)
    assert got["vendor_name"] == "BaskinnBRobins" and out.fields["vendor_name"].confidence <= 0.8
    assert Decimal(got["total"]) == 4
