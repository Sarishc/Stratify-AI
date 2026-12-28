"""Build the sample invoice used on the website and in onboarding, and record what the engine really reads from it.

    python -m evals.sample ../frontend

The invoice is invented. Its printed total has two digits swapped, the kind of slip the checks exist to catch.
"""
import json
import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from app.extraction import engine, pdf
from app.extraction.validate import FIELDS
from evals.corpus import Doc, classic

ITEMS = [("Pallet wrap 500 mm", D(24), D("8.50")), ("Corrugated boxes, medium", D(400), D("1.15")), ("Kraft paper tape", D(36), D("3.25"))]


def main(target: Path) -> None:
    items = [(n, q, p, q * p) for n, q, p in ITEMS]
    subtotal = sum(i[3] for i in items)
    tax = D("62.48")
    doc = Doc("invoice", "Delmar Packaging", "delmarpack.example", "INV-40718", date(2026, 3, 17), date(2026, 4, 16), "USD", "PO-2291",
              "Net 30", items, D(0), D(0), D(8), tax, subtotal, D("834.48"), "Copperline Brewing")  # adds up to 843.48
    data = classic(doc)
    result = engine.run(data, "application/pdf")
    pdf.picture(data, 0, 130).save(target / "public/sample-invoice.png", optimize=True)
    (target / "public/sample-invoice.pdf").write_bytes(data)
    (target / "lib/sample.json").write_text(json.dumps({
        "fields": [{"name": n, "label": FIELDS[n][0], "value": f.value, "confidence": f.confidence, "bbox": f.bbox}
                   for n, f in sorted(result.fields.items(), key=lambda x: list(FIELDS).index(x[0]))],
        "issues": [{"code": n.code, "field": n.field, "message": n.message} for n in result.checks + result.notes],
    }, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
