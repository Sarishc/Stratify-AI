"""Layouts of ordinary English business invoices that once were misread. Every page here is made up; only the arrangement comes from real ones."""
from tests.test_rules import read

AGENCY = """
WXAB   INVOICE
Agency:   Harbour Media, Inc.   Invoice #   2337351-1
Advertiser   Friends of Bay Parks, Inc.   Invoice Date   01/26/2020
Order Date   01/02/2020
Send Payment To:   WXAB
Date   Program   Length   Rate
01/20/2020   Morning News   30   250.00
01/21/2020   Evening News   30   375.00
Total Spots   2
Gross Total   $625.00
Agency Commission   $93.75
Net Amount Due   $531.25   Payment terms 30 days
"""


def test_an_agency_commission_comes_off_the_gross():
    _, got, found = read(AGENCY)
    assert (got["subtotal"], got["discount"], got["total"]) == ("625.00", "93.75", "531.25")
    assert got["issue_date"] == "2020-01-26" and got["invoice_number"] == "2337351-1" and "total_mismatch" not in found


def test_the_customer_beside_its_label_is_not_the_supplier():
    out, got, _ = read(AGENCY)
    assert got["vendor_name"] == "WXAB"
    out, got, _ = read(AGENCY.replace("WXAB", "").replace("Send Payment To:", ""))
    vendor = out.fields.get("vendor_name")
    assert vendor is None or vendor.value not in ("Harbour Media, Inc.", "Friends of Bay Parks, Inc.") or vendor.confidence < 0.85


def test_a_tax_charged_after_the_commission_is_part_of_the_total():
    _, got, _ = read(AGENCY + "Sales tax 8%   42.50\nAmount Due   573.75\n")
    assert got["total"] == "573.75" and got["tax"] == "42.50"


PLAIN = """
Fernwood Supply LLC   INVOICE
Invoice No:   F-2210   Order Date:   02 Mar 2025
Item   Qty   Price   Amount
Shelf   2   50.00   100.00
SUB_TOTAL:   100.00
BALANCE   DUE: 100.00 USD
"""


def test_an_order_date_is_not_passed_as_the_invoice_date():
    out, got, _ = read(PLAIN)
    assert got.get("issue_date") is None or out.fields["issue_date"].confidence <= 0.6
    assert got["subtotal"] == got["total"] == "100.00"


def test_an_unreadable_date_does_not_borrow_the_due_date():
    _, got, _ = read(PLAIN.replace("Order Date:   02 Mar 2025", "Date:   Due Date: 06-Sep-2025"))
    assert got.get("issue_date") != "2025-09-06"


def test_the_owner_of_the_bank_account_is_not_passed_as_the_supplier():
    out, _, _ = read(PLAIN.replace("Fernwood Supply LLC", "").strip("\n") + "\nAccount holder: Mary Major\n")
    vendor = out.fields.get("vendor_name")
    assert vendor is None or vendor.value != "Mary Major" or vendor.confidence < 0.85


def test_a_web_address_that_matches_the_customer_does_not_vouch_for_the_supplier():
    out, _, _ = read(PLAIN.replace("Fernwood Supply LLC", "").strip("\n") + "\nIn Account With: Bluebird Trading Inc.\nap@bluebirdtrading.com\n")
    vendor = out.fields.get("vendor_name")
    assert vendor is None or "Bluebird" not in vendor.value or vendor.confidence < 0.85


def test_a_period_is_not_passed_as_the_invoice_date():
    out, got, _ = read(PLAIN.replace("Order Date:   02 Mar 2025", "Invoice Date   02/19/2025 - 02/23/2025"))
    assert got.get("issue_date") is None or out.fields["issue_date"].confidence < 0.85


def test_labels_and_misread_rules_are_not_passed_as_the_supplier():
    out, _, _ = read(PLAIN.replace("Fernwood Supply LLC", "Coop:"))
    assert "vendor_name" not in out.fields or out.fields["vendor_name"].value != "Coop"
    out, _, _ = read(PLAIN.replace("Fernwood Supply LLC", "Remit Address:   l NVO | Cc E"), ocr=True)
    vendor = out.fields.get("vendor_name")
    assert vendor is None or vendor.confidence < 0.85
