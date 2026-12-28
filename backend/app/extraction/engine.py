"""The extraction pipeline, from file bytes to checked fields."""
from collections.abc import Sequence

from app.core.config import get_settings
from app.core.logging import log
from app.extraction import ai, embedded, providers, reader, rules, second_look, validate
from app.extraction.types import CustomSpec, Extraction, Note, Page


def run(data: bytes, mime: str, custom: Sequence[CustomSpec] = (), use_ai: bool = False, budget: providers.Budget | None = None) -> Extraction:
    look = second_look.of(data, mime)

    def compare(fields, pages):
        notes = look(fields, pages) if look else []
        return notes + (embedded.compare(data, fields) if mime == "application/pdf" else [])
    return from_pages(*reader.read(data, mime), custom, use_ai, compare, budget)


def from_pages(pages: list[Page], method: str, custom: Sequence[CustomSpec] = (), use_ai: bool = False,
               look: second_look.Look | None = None, budget: providers.Budget | None = None) -> Extraction:
    result = _finish(rules.extract(pages, custom), pages, method, look)
    if use_ai and result.doc_type not in ("bank_statement", "financial_report") and \
            (get_settings().ai_when == "always" or not is_clean(result, float(validate.LEAST_SURE))):
        # Asked only when it can help. The checks then run on what both readers found, starting again from the first reading.
        result = rules.extract(pages, custom)
        try:
            result = ai.assist(pages, result, custom, budget)
        except ai.AIUnavailable as exc:
            # The rules result stands, and the reviewer is told it was not double-checked.
            if exc.reason == "allowance_used":
                log.info("ai_allowance_used")
            else:  # an error, so the operator gets an email about it (services/watch.py)
                log.error("ai_unavailable", reason=exc.reason)
            result.cost_usd = exc.cost_usd
            result.notes.append(Note("ai_unavailable", "This month's allowance for AI-assisted checking is used up. These values come from "
                                     "Stratify's own reader only." if exc.reason == "allowance_used" else "AI-assisted checking was unavailable. These values come from "
                                     "Stratify's own reader only. Choose “Read again” to try once more."))
        result = _finish(result, pages, method, look)
    return result


def _finish(result: Extraction, pages: list[Page], method: str, look: second_look.Look | None) -> Extraction:
    """Compare with the picture of the page, run the checks and settle how sure each value is."""
    result.page_count, result.text_method = len(pages), method
    if look:
        result.notes += look(result.fields, pages)
    if result.doc_type == "receipt" and method in ("ocr", "mixed"):
        # Measured at 71 to 85% of key fields right (EVALUATION.md): not good enough to go without a person.
        result.notes.append(Note("photographed_receipt", "Receipts read from a photo or scan are always checked by a person."))
    checked = validate.check(result.doc_type, result.fields, result.items)
    validate.calibrate(result.fields, checked, validate.disputed(result.notes))
    result.checks = checked.notes
    return result


def is_clean(result: Extraction, threshold: float) -> bool:
    """Nothing to resolve: no findings, and every extracted value above the confidence threshold."""
    return not result.notes and not result.checks and all(f.confidence >= threshold for f in result.fields.values())
