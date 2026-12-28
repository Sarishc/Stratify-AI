"""Deterministic extraction: find labels, read the value beside or below them, keep the evidence.

Runs entirely on our own servers. Every value is copied from the page; a field that is not
printed on the document comes back empty.
"""
import re
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from decimal import Decimal
from itertools import product

from app.extraction import parse
from app.extraction.types import CustomSpec, Extraction, Field, Item, Line, Note, Page, Segment, Word
from app.extraction.validate import term_days

NAME = "rules-2"


# --- layout --------------------------------------------------------------------------------------

def layout(page: Page) -> list[Line]:
    """Group words into lines, and lines into segments separated by column gaps."""
    if not page.words:
        return []

    def level(w: Word) -> float:
        return w.cy - page.skew * w.x0

    rows: list[list[Word]] = []
    total = tallest = 0.0  # of the last row, kept as we go: adding them up again for each word takes minutes on a hostile page
    for w in sorted(page.words, key=level):
        if rows:
            last = rows[-1]
            if abs(level(w) - total / len(last)) < 0.5 * max(min(w.height, tallest), 1):
                last.append(w)
                total, tallest = total + level(w), max(tallest, w.height)
                continue
        rows.append([w])
        total, tallest = level(w), w.height
    # OCR boxes hug the glyphs, so the same gap is a larger multiple of their height.
    wide = 1.25 if page.ocr else 0.85
    lines = []
    for row in rows:
        row.sort(key=lambda w: w.x0)
        height = sorted(w.height for w in row)[len(row) // 2]
        groups = [[row[0]]]
        for prev, w in zip(row, row[1:], strict=False):
            if w.x0 - prev.x1 > wide * height or prev.text.endswith(":") and w.x0 - prev.x1 > 0.6 * height:
                groups.append([w])
            else:
                groups[-1].append(w)
        lines.append(Line([part for g in groups for part in split_label(Segment(g, page))], page))
    return lines


JOINED_LABEL = re.compile(r"(?<=\S)\s+((?:(?:tax\s+)?invoice\s*(?:no|number|date|#)\.?|date|due(?:\s+date)?|terms)\s*:)", re.I)
QUALIFIER = re.compile(r"\b(?:invoice|issue|due|order|delivery|tax|po|receipt|payment|ship\w*|bill\w*|document|credit|note|supply|expiry|"
                       r"value|of|print|sales?|transaction|start|end)$", re.I)


def split_label(seg: Segment) -> list[Segment]:
    """An address that runs up to a label in the next column: "Harbour Supplies AG Invoice No:"."""
    m = JOINED_LABEL.search(seg.text)
    if not m or QUALIFIER.search(seg.text[:m.start()]):
        return [seg]
    label = words_at(seg, m.start(1), len(seg.text))
    name = [w for w in seg.words if w not in label]
    return [Segment(name, seg.page), Segment(label, seg.page)] if name and label else [seg]


def evidence(words: Sequence[Word], page: Page) -> tuple[list[float], float]:
    box = [min(w.x0 for w in words) / page.width, min(w.y0 for w in words) / page.height,
           max(w.x1 for w in words) / page.width, max(w.y1 for w in words) / page.height]
    return [round(min(1.0, max(0.0, v)), 4) for v in box], min(w.conf for w in words)


def words_at(seg: Segment, start: int, end: int) -> list[Word]:
    """The words of a segment that cover characters start:end of its text."""
    out, pos = [], 0
    for w in seg.words:
        if pos < end and pos + len(w.text) > start:
            out.append(w)
        pos += len(w.text) + 1
    return out or seg.words


# --- classification ------------------------------------------------------------------------------

TITLES = (
    ("credit_note", r"credit\s*(note|memo)|\brechnungskorrektur\b|\bstornorechnung\b|\bavoir\b(?=\s*n)|\bnota\s+de\s+cr[ée]dito\b|\bgutschrift\b|\bfacture\s+d.avoir\b|"
        r"\bnota\s+di\s+credito\b"),
    ("bank_statement", r"(bank|account)\s+statement|statement\s+of\s+account"),
    ("financial_report", r"balance\s+sheet|profit\s+(and|&)\s+loss|income\s+statement|cash\s+flow\s+statement"),
    ("purchase_order", r"purchase\s*order|\bnota\s+de\s+encomenda\b|\bbestellung\b|\bbon\s+de\s+commande\b|\borden\s+de\s+compra\b"),
    ("receipt", r"\breceipt\b|\bcash\s*(?:bill|sales?)\b|\bfac?tura\s+simplificada\b|\btal[ãa]o\b|\brecibo\b|\bquittung\b|\bkassenbon\b"),
    ("invoice", r"(?:\b|tax)invoice\b|\bfac?tura\b|\bfacture\b|\b\w*rechnung\b(?!s)|\br\s?e\s?c\s?h\s?n\s?u\s?n\s?g\b|\bfattura\b|\bfactuur\b"),
)
HINTS = (
    ("bank_statement", r"opening\s+balance|closing\s+balance|beginning\s+balance|ending\s+balance"),
    ("receipt", r"\bcashier\b|\bchange\s+due\b|\bcard\s+ending\b|\bvisa\b|\bmastercard\b|auth\s+code|\btendered\b|"
                r"thank\s+you\s+for\s+(shopping|your\s+visit)|\bslip\s+no\b|\bitem\s+count\b|\bmultibanco\b|\btroco\b|"
                r"\bprocessado\s+por\s+program"),
    ("invoice", r"\bbill\s+to\b|\bamount\s+due\b|\bdue\s+date\b|\bremit\b"),
    ("purchase_order", r"\bship\s+to\b.*|\brequested\s+by\b|\bdelivery\s+date\b"),
)
LABEL_TAIL = re.compile(r"^\s*(no\b|num|#|:|date|id\b|ref|total|nr|amount)", re.I)


TENDERED = re.compile(r"^\W*(?:cash\w{0,3}|tunai|bayar|dinheiro|recebido|entregue|(?:amount\s+)?tendered|bar|esp[èe]ces|contanti|efectivo)\b.*\d", re.I | re.M)
GIVEN_BACK = re.compile(r"^.*\b(?:change\w{0,3}|troco|kembali(?:an)?|kembalian|r[üu]ckgeld|rendu|resto|cambio)\b.*\d", re.I | re.M)


def classify(lines: list[Line]) -> str:
    scores: dict[str, float] = {}
    first = [ln for ln in lines if ln.page.number == lines[0].page.number]
    heights = sorted(s.height for ln in first for s in ln.segments)
    typical = heights[len(heights) // 2]
    for i, line in enumerate(first):
        for seg in line.segments:
            for kind, rx in TITLES:
                if not (m := re.search(rx, seg.text, re.I)):
                    continue
                score = 1.0
                if kind == "purchase_order" and re.match(r"\s*(?:nr\b\.?|no\b\.?)?\s*:", seg.text[m.end():], re.I):
                    continue  # "Bestellung: 2018092011804" refers to an order
                if len(seg.text) - (m.end() - m.start()) < 6:  # stands alone, so it is a title
                    score += 3
                elif LABEL_TAIL.match(seg.text[m.end():]):
                    # "Invoice No" says what this is. "Purchase Order No" is as often a reference to another one.
                    score += 0 if kind == "purchase_order" else 1.5
                if seg.height > 1.25 * typical:
                    score += 2
                if i < max(4, len(first) * 0.25):
                    score += 1
                scores[kind] = max(scores.get(kind, 0), score)
    text = "\n".join(ln.text for ln in lines)
    for kind, rx in HINTS:
        scores[kind] = scores.get(kind, 0) + 0.8 * min(3, len(re.findall(rx, text, re.I)))
    if TENDERED.search(text) and GIVEN_BACK.search(text) and scores.get("credit_note", 0) < 3:
        scores["receipt"] = max(scores.values()) + 2  # paid at the counter, whatever the heading says
    if max(scores.values()) < 1.5 and MONEY_LINE.search(text) and not re.search(r"\b(?:bill|ship|sold|invoice)\s+to\b|\bcustomer\b", text, re.I):
        return "receipt"  # goods and a total, no title and no addressee
    best = max(scores, key=lambda k: scores[k], default="other")
    return best if scores.get(best, 0) >= 1.5 else "other"


# --- labelled values -----------------------------------------------------------------------------

SEP = r"\s*(?:[:#.\-–]\s*|\bno\b\.?|\bnumber\b)*\s*"
NUM_WORD = r"(?:no\b\.?|number|num\b\.?|nr\b\.?|#|id\b|ref(?:erence)?\b\.?)"
FALLBACK_NUMBER = [rf"(?:transaction|trans|order|ticket|check)\s*{NUM_WORD}", r"\bour\s+ref(?:erence)?\b\.?", rf"^{NUM_WORD}(?=[\s:])"]
ORDER_DATE = r"(?:order|po|purchase\s+order)\s+date"
LABELS: dict[str, list[str]] = {
    "invoice_number": [rf"(?:tax\s*)?invoice\s*{NUM_WORD}", r"\w*rechnung\s*(?:\(\d{3}\)\s*)?(?:nr\b\.?|nummer|no\b\.?|#)", r"\bbeleg[\s-]*(?:nr\b\.?|nummer)",
                       r"\b(?:rechnungskorrektur|gutschrift)\s*(?:\(\d{3}\)\s*)?(?:nr\b\.?|nummer|#)", rf"\bfac?tura(?:[\s/-]*(?:recibo|simplificada))*\s*(?:{NUM_WORD}|n\W|:)",
                       r"\brechnungs?[\s-]*(?:nummer|nr\b\.?|no\b\.?)", r"\bfacture\s*(?:n\W{0,2}|num[ée]ro)", r"\bfattura\s*n\W{0,2}", rf"inv\b\.?\s*{NUM_WORD}",
                       rf"credit\s+(?:note|memo)\s*{NUM_WORD}",
                       rf"receipt\s*{NUM_WORD}", rf"bill\s*{NUM_WORD}", rf"document\s*{NUM_WORD}",
                       r"\bfactuur\s*(?:nr\b\.?|nummer)", r"(?:tax\s+)?invoice\s*:", r"^(?:tax\s+)?invoice(?=\s+\S*\d)"],
    "po_number": [rf"(?:purchase\s+order|customer\s+p\.?o\.?|your\s+p\.?o\.?|p\.\s?o\.?|po)\s*{NUM_WORD}",
                  r"\bp\.?o\.?\s*:", r"purchase\s+order\s*:", r"^purchase\s+order(?=\s+\S*\d|\s*$)", r"^po\b(?=\s+\S*\d)"],
    "issue_date": [r"(?:invoice|inv\.?|issue|bill|credit\s+note|receipt|document|tax)\s+date",
                   r"date\s+(?:of\s+issue|issued|of\s+invoice)", r"\bissued(?:\s+on)?\b", r"^\W*dated?\b",
                   r"\bdata\s+(?:de\s+)?emiss[ãa]o\b", r"^\W*(?:data|datum|fecha|tanggal|tarikh)\b", r"\b(?:rechnungs|"
                   r"beleg)[\s-]*datum\b|\bfactuur\s*datum\b", r"\bdate\s+(?:de\s+(?:la\s+)?)?facture\b|\bdate\s+d.[ée]mission\b", ORDER_DATE],
    "due_date": [r"(?:payment\s+)?due\s+(?:date|on|by)", r"date\s+due", r"payment\s+due(?!\s+(?:within|in)\b)",
                 r"pay(?:able)?\s+(?:by|before)", r"^due\b(?!\s+(?:on|upon)\s+receipt)",
                 r"\bdata\s+(?:de\s+)?vencimento\b|\bvencimento\b", r"\bf[äa]llig(?:\s+am|keit)?\b", r"\b[ée]ch[ée]ance\b", r"\bscadenza\b",
                 r"\b(?:[üu]berweisen|zahlbar|zahlung)\b(?!.*skonto).{0,40}?\bbis(?:\s+(?:zum|sp[äa]testens))?\b", r"\bremit\b.{0,20}\buntil\b", r"\b[àa]\s+(?:payer|"
                 r"r[ée]gler)\s+avant\b"],
    "payment_terms": [r"(?:payment|credit)\s+terms?", r"^terms?\b(?!\s*(?:and|&))"],
}
# Portuguese law fixes the form of a document number: type, series, number.
SERIES_NUMBER = re.compile(r"\b(?:FS|FT|FR|FAC|VD|NC|FTR|FTS)\s?[A-Z0-9.]{1,22}\s?/\s?\d{1,10}\b")
VALUE_ID = re.compile(r"(?=[A-Z0-9/_.\-]*\d)[A-Z0-9][A-Z0-9/_.\-]{1,29}(?<![.\-/])", re.I)
TERMS = re.compile(r"\bnet\s*\d{1,3}(?:\s*days)?\b|\bdue\s+(?:up)?on\s+receipt\b|\b\d{1,2}(?:\.\d)?%\s*(?:/|,)?\s*\d{1,3},?\s*net\s*\d{1,3}\b|"
                   r"\b\d{1,3}\s+days(?:\s+(?:net|from\s+\w+\s+date|end\s+of\s+month))?\b|\bcash\s+on\s+delivery\b|\bC\.?O\.?D\b|"
                   r"\bprepaid\b|\bend\s+of\s+month\b", re.I)

Reader = Callable[[str], tuple[str, int, int, float] | None]  # text -> value, start, end, certainty


def find_labelled(lines: list[Line], patterns: Sequence[str], reader: Reader,
                  reject: Callable[[Segment, re.Match], bool] | None = None) -> Field | None:
    best: tuple[float, Field] | None = None
    for rank, pattern in enumerate(patterns):
        rx = re.compile(pattern, re.I)
        for li, line in enumerate(lines):
            for si, seg in enumerate(line.segments):
                m = rx.search(seg.text)
                if not m or (reject and reject(seg, m)):
                    continue
                for candidate, start, base in _near(lines, li, si, m):
                    if candidate is not seg and re.match(r"\W*[^\W\d_]{3,}[^\d:]*:", candidate.text):
                        continue  # it begins with a label of its own: "Date: (unreadable)    Due date: 06-Sep-2022"
                    if not (hit := reader(candidate.text[start:])):
                        continue
                    value, a, b, certainty = hit
                    used = words_at(candidate, start + a, start + b)
                    box, ocr = evidence(used, candidate.page)
                    score = base * certainty * ocr
                    if best is None or score - 0.03 * rank > best[0]:
                        best = (score - 0.03 * rank, Field(value, round(score, 3), candidate.page.number, box,
                                                           f"{m[0].strip()} {candidate.text[start:][a:b]}".strip()))
                    break
    return best[1] if best else None


def _near(lines: list[Line], li: int, si: int, m: re.Match):
    """Where a label's value can be: after it, to its right, or below it."""
    line = lines[li]
    seg = line.segments[si]
    yield seg, m.end(), 0.97
    beside = next((s for s in line.segments[si + 1:] if re.search(r"\w", s.text)), None)  # a colon can stand in a column of its own
    if beside:
        yield beside, 0, 0.95
    elif li + 1 < len(lines) and lines[li + 1].page is seg.page and lines[li + 1].y0 < seg.y1:  # set a little lower than its label
        if lower := next((s for s in lines[li + 1].segments if s.x0 > seg.x1), None):
            yield lower, 0, 0.9
    for below in lines[li + 1:li + 4]:
        if below.page is not seg.page or below.y0 - seg.y1 > 3.5 * seg.height:
            break
        for other in below.segments:
            if other.x0 < seg.x1 and other.x1 > seg.x0 and abs(other.x0 - seg.x0) < 12 * seg.height:
                # In a row of headings, a value belongs to the heading it lines up with best.
                if min(line.segments, key=lambda h: abs(h.x0 - other.x0)) is seg:
                    yield other, 0, 0.9
                    return


def read_id(text: str) -> tuple[str, int, int, float] | None:
    if (m := SERIES_NUMBER.search(text)) and m.start() < 12:
        return m[0], m.start(), m.end(), 1.0
    lead = re.match(SEP, text, re.I).end()
    m = VALUE_ID.match(text, lead)
    if not m or parse.dates(m[0]) or re.fullmatch(r"\d{1,2}|\d+/AT", m[0]):  # n/AT is the certificate of the till's software
        return None
    return m[0], m.start(), m.end(), 1.0


def date_reader(order: str | None) -> Reader:
    def read(text: str):
        found = parse.dates(text[:40], order)
        if not found or found[0][1] > 16:
            return None
        value, a, b, unsure = found[0]
        if len(found) > 1 and re.fullmatch(r"\s*(?:-|–|to)\s*", text[b:found[1][1]]):
            unsure = True  # a period, "02/19/20 - 02/19/20", is not the day of the invoice
        return value.isoformat(), a, b, 0.6 if unsure else 1.0
    return read


def read_terms(text: str):
    if m := TERMS.search(text[:60]):
        return " ".join(m[0].split()), m.start(), m.end(), 1.0
    return None


# --- amounts -------------------------------------------------------------------------------------

AMOUNTS: dict[str, list[str]] = {
    "total": [r"\bgrand\s*total\b|\bnett\s+total\b|\bbrutto(?:summe|betrag)\b|\bendbetrag\b|\bgesamtsumme\b|\b(?:summe|gesamt(?:betrag)?|betrag)\s*,?\s*(?:inkl|brutto|"
        r"mit\s+(?:ust|mwst))|\bmontant\s+t\.?t\.?c\b|\btotal\s+geral\b|\bgesamtbetrag\b|\brechnungsbetrag\b|\btotal\s+ttc\b|\btotale\s+fattura\b",
              r"\btotal\s+(?:a\s+pagar|à\s+payer)\b|\b(?:valor|importe)\s+total\b", r"\b(?:invoice|order|credit|receipt)\s+total\b", r"\btotal\s+(?:amount\s+)?(?:due|payable)\b",
              r"\btotal\s*(?:amount|incl\w*|inc\.?|with\s+(?:vat|tax)|to\s+pay|credit(?:ed)?)\b", r"^\W*(?:\d{1,3}\s*)?tota[l1]?\b(?!\W+(?:(?:tax|vat|gst)\b(?!\W*incl)|discount|"
              r"savings|qty|quantity|items?|units?|ex|excl|net|before|paid|hours|weight|iva|de\s+imposto|h\.?t|pago|poupan|sav|bill\s+disc))", r"\bamount\s+(?:due|payable)\b",
              r"\bbalance\s+due\b|\bdue\s+payable\b|\bzahlbetrag\b|\bnet\s+[àa]\s+payer\b", r"\bnet\s+total\b", r"\bamount\s*:?$"],
    "subtotal": [r"\bsub[\s_-]*total\b", r"\bnetto(?:summe|wert)\b|\b(?:summe|gesamt(?:betrag)?|betrag)\s*,?\s*(?:netto|exkl)|\b\w*(?:summe|betrag)\s+(?:ohne|netto)\b|"
        r"\bmontant\s+h\.?t\b", r"\btotal\s+(?:ex\w*|net|before)\b", r"\bnet\s+(?:amount|total)\b(?!\s+(?:due|payable))",
                 r"\b(?:taxable|goods)\s+(?:amount|value|total)\b", r"\bzwischensumme\b|\bnettobetrag\b|\bsous-?\s?total\b|\btotal\s+h\.?t\b|"
                 r"\bbase\s+imponible\b|\bimponibile\b|\btotal\s+(?:sem|s/)\s*iva\b|\bil[íi]quido\b"],
    "discount": [r"\bdiscount\b", r"\brebate\b", r"\bcoupon\b"],
    "tax": [r"\b(?:sales\s+|state\s+|city\s+|county\s+|total\s+)?tax\b(?!\s*(?:id|no|number|invoice|reg|date|able))",
            r"\bumsatzsteuer\b(?!\W*(?:id|nr|satz))|\bmehrwertsteuer\b|\bsteuerbetrag\b|\bust\b(?!\W*(?:id|nr))", r"\bpb\s?1\b|\bp\.?\s?rest[\w.]*|\bpajak\b|"
            r"\bppn\b", r"\b(?:total\s+)?(?:vat|gst|hst|pst|qst|cgst|sgst|igst|tva|mwst|iva)\b"
            r"(?!\s*(?:id|no\b|number|reg|#|:?\s*[A-Z]{2}\d))"],
    "shipping": [r"\bversand(?:kosten)?\b|\bfrais\s+de\s+port\b|\bfracht(?:kosten)?\b", r"\bshipping(?!\s+(?:address|to|method|"
        r"date))\b", r"\bfreight\b", r"\bdelivery\s+(?:fee|charge|cost)s?\b",
                 r"\b(?:postage|carriage)\b", r"\bhandling\b"],
}
NOT_TOTAL = re.compile(r"sub[\s_-]*tota|excl|before\s+tax|\bpaid|saved|tender|change|discount|\bqty|rounding|\bder\s+(?:zu|ab)schl|\bohne\b|\bnetto\b|anzahlung|rabatt", re.I)


def amount_lines(lines: list[Line], kind: str, mark: str, cents: bool = False) -> list[tuple[int, Decimal, Field, Line]]:
    """Every line that states this amount, as (label rank, value, field, line). With `cents`, a bare whole number is a count, not an amount."""
    out = []
    for line in lines:
        if header_of(line):
            continue
        for si, seg in enumerate(line.segments):
            hit = next(((r, m) for r, p in enumerate(AMOUNTS[kind]) if (m := re.search(p, seg.text, re.I))), None)
            if hit is None and kind == "total" and si and re.fullmatch(r"\W*(?:balance|amount|total|net)\W*", line.segments[si - 1].text, re.I) and \
                    (m := re.match(r"\W*(?:due|payable)\b", seg.text, re.I)):
                hit = 5, m  # "BALANCE    DUE: 418.73"
            if hit is None:
                continue
            rank, m = hit
            if kind == "total" and NOT_TOTAL.search(seg.text[:m.end() + 12]):
                continue
            if kind == "tax" and NOT_TAX.search(seg.text) or kind == "subtotal" and re.search(r"\bincl", seg.text, re.I):
                continue
            # The amount is the last number to the right of its label: "VAT 20% on 100.00    20.00".
            candidates = []
            for s in line.segments[si:]:
                if candidates and OTHER_LABEL.match(s.text):
                    break  # "Net due  $19,490.50  Payment terms 30 days": what follows belongs to another label
                candidates += [(s, a) for a in parse.money(s.text, mark) if (s is not seg or a[1] >= m.end() - 1)
                               and _is_amount(s.text[a[1]:a[2]], len(line.segments) > 1 and not cents)]
            if not candidates and (below := _below(lines, line, seg, mark)):
                candidates = [below]
            if not candidates:
                continue
            s, (value, a, b) = candidates[-1]
            box, ocr = evidence(words_at(s, a, b), s.page)
            out.append((rank, value, Field(parse.canonical(value), round(0.95 * ocr, 3), s.page.number, box,
                                           f"{seg.text[m.start():].strip() if s is not seg else m[0].strip()} {s.text[a:b].strip()}"[:200]), line))
            break
    return out


OTHER_LABEL = re.compile(r"\W*(?!(?:" + "|".join(parse.CODES) + r")\b)[^\W\d_]{4,}", re.I)
PRINTED_CENTS = re.compile(r"\d[.,]\d{2}(?!\d)")
NOT_TAX = re.compile(r"withh|retention|\bsummary\b|\bgst\s+(?:id|reg)|incl(?!uded\s+in)\w*|excl\w*|\bbefore\b|\btax\s+invoice\b|\bpre-?tax\b|\binkl|\bohne\b|rabatt|fracht|"
    r"aufschl[üu]sselung", re.I)


def _is_amount(raw: str, loose: bool) -> bool:
    """A bare small integer beside a label is a rate, a count or a page number, not an amount."""
    return bool(re.search(r"[.,]\d{2}\b|[$€£₹¥]|\d[.,\s]\d{3}\b", raw)) or (loose and re.fullmatch(r"\s*\d{2,7}\s*", raw) is not None)


def _below(lines: list[Line], line: Line, seg: Segment, mark: str):
    """Totals laid out as a header row with the amounts underneath."""
    i = next(n for n, ln in enumerate(lines) if ln is line)
    for nxt in lines[i + 1:i + 2]:
        if nxt.page is not line.page or nxt.y0 - line.y1 > 3 * seg.height:
            return None
        for other in nxt.segments:
            found = [a for a in parse.money(other.text, mark) if _is_amount(other.text[a[1]:a[2]], False)]
            if found and other.x0 < seg.x1 + 2 * seg.height and other.x1 > seg.x0 - 2 * seg.height and \
                    not re.search(r"[A-Za-z]{4,}", other.text):
                return other, found[-1]
    return None


TAX_TABLE = re.compile(r"\b(?:gst|vat|sst|tax|iva)\s*sum|^\W*(?:tax|gst|vat)\s*(?:code|rate|type)\b|^\W*(?:%\s*)?(?:taxa|iva|mwst|ust|tva)\b.*"
                       r"(?:base|incid|tribut|netto|valor|total|imposto)|\bincid[êe]ncia\b|^\W*(?:vat|tax|gst)\b.*\bnet\b.*\bgross\b", re.I)


def tax_table(lines: list[Line], mark: str) -> tuple[set[int], list[tuple[Decimal, Decimal, Segment, int, int]]]:
    """The summary of tax by rate that many receipts print. Its totals are not the document's total.

    Returns the lines it covers, and (net, tax, evidence) for rows whose own arithmetic holds."""
    covered: set[int] = set()
    for i, ln in enumerate(lines):
        if TAX_TABLE.search(ln.text) and not any(_is_amount(ln.text[a:b], False) for _, a, b in parse.money(ln.text, mark)):
            covered, rows = _tax_rows(lines, i, mark)
            if rows:
                return covered, rows
    # No heading was readable. A row with a rate, a net, a tax and their sum explains itself.
    for i, ln in enumerate(lines):
        if re.search(r"\d\s*%", ln.text) and i and sum(_is_amount(ln.text[a:b], False) for _, a, b in parse.money(ln.text, mark)) >= 3:
            covered, rows = _tax_rows(lines, i - 1, mark)
            if rows and all(any(abs(n + t - v) <= Decimal("0.01") for v, *_ in parse.money(ln.text, mark)) for n, t, *_ in rows[:1]):
                return covered, rows
            break
    return covered, []


def _tax_rows(lines: list[Line], start: int, mark: str) -> tuple[set[int], list[tuple[Decimal, Decimal, Segment, int, int]]]:
    covered, rows = {id(lines[start])}, []
    above: list[Decimal] = []  # a rate printed on the line over its amounts
    for line in lines[start + 1:start + 10]:
        found = [(v, s, a, b) for s in line.segments for v, a, b in parse.money(s.text, mark) if _is_amount(s.text[a:b], False)]
        rates = [Decimal(r.replace(",", ".")) for r in re.findall(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,4})?)\s*%", line.text)]
        if len(found) < 2:
            if rows and not found and not rates:
                break
            above = rates
            continue
        covered.add(id(line))
        if re.match(r"\W*tota", line.text, re.I):
            break
        rates += above + [v for v, *_ in found if 0 < v < 30]
        above = []
        pairs = [(x, y) for x, y in zip(found, found[1:], strict=False)]
        for (net, *_), (tax, seg, a, b) in pairs + [(y, x) for x, y in pairs]:  # some tills print the tax first
            gross = any(abs(net + tax - v) <= Decimal("0.01") and v not in (net, tax) for v, *_ in found)
            if 0 <= tax < net and (gross or any(abs(net * r / 100 - tax) <= Decimal("0.02") for r in rates if r != tax)):
                rows.append((net, tax, seg, a, b))
                break
    return covered, rows


def tendered(lines: list[Line], mark: str) -> Decimal | None:
    """What was paid at the counter: cash handed over less the change given back."""
    def last(rx: re.Pattern) -> Decimal | None:
        for line in reversed(lines):
            if rx.search(line.text) and (found := [a for a in parse.money(line.segments[-1].text, mark)]):
                return abs(found[-1][0])
        return None
    cash, change = last(TENDERED), last(GIVEN_BACK)
    return cash - change if cash is not None and change is not None and cash > change else None


def _after_rounding(lines: list[Line], totals: list, mark: str) -> Field | None:
    """Cash totals are rounded to the nearest coin: the amount owed is the printed total plus the printed rounding."""
    amounts = [(v, s, a, b) for ln in lines for s in ln.segments for v, a, b in parse.money(s.text, mark) if _is_amount(s.text[a:b], False)]
    for line in lines:
        if not re.search(r"\brounding\b|\barredondamento\b", line.text, re.I):
            continue
        for step, *_ in parse.money(line.segments[-1].text, mark):
            for t in totals if 0 < abs(step) < Decimal("0.05") else ():
                for v, s, a, b in amounts:
                    if v != t[1] and v - t[1] == step:
                        box, ocr = evidence(words_at(s, a, b), s.page)
                        return Field(parse.canonical(v), round(0.95 * ocr, 3), s.page.number, box, s.text[:200])
    return None


def read_amounts(all_lines: list[Line], mark: str, table_end: int, doc_type: str) -> dict[str, Field]:
    fields: dict[str, Field] = {}
    # Where amounts are printed with cents, "Total units 30" counts something.
    cents = sum(bool(PRINTED_CENTS.search(s.text)) for ln in all_lines for s in ln.segments) >= 2
    covered, rates = tax_table(all_lines[table_end:], mark)
    lines = [ln for ln in all_lines if id(ln) not in covered]
    tail = [ln for ln in all_lines[table_end:] if id(ln) not in covered] or lines
    for kind in ("subtotal", "discount", "shipping"):
        if found := amount_lines(tail, kind, mark, cents):
            fields[kind] = min(found, key=lambda f: f[0])[2]
    if "discount" in fields:  # printed as -10.00, (10.00) or 10.00; stored as the amount taken off
        fields["discount"].value = fields["discount"].value.lstrip("-")

    totals = amount_lines(tail, "total", mark, cents) or amount_lines(lines, "total", mark, cents)
    totals = [t for t in totals if t[1]] or totals  # "Total 0.00" beside a real total is some other sum
    if totals:
        rank = min(t[0] for t in totals)
        fields["total"] = [t for t in totals if t[0] == rank][-1][2]  # running totals repeat; the last one counts
        if doc_type == "receipt":
            paid = tendered(tail, mark)
            if proven := next((t for t in reversed(totals) if t[1] == paid), None):
                fields["total"] = proven[2]
                proven[2].confidence = max(proven[2].confidence, 0.97)
            elif rounded := _after_rounding(tail, totals, mark):
                fields["total"] = rounded
            elif len({t[1] for t in totals}) > 1:  # before and after rounding, or with and without tax
                fields["total"] = totals[-1][2]
                totals[-1][2].confidence = min(totals[-1][2].confidence, 0.7)
        # "Balance due" is lower than the total when part has been paid. The invoice total is what we record.
        taxes = amount_lines(tail, "tax", mark, cents)
        total_lines = {id(t[3]) for t in totals}
        taxes = [t for t in taxes if id(t[3]) not in total_lines]
    else:
        taxes = amount_lines(tail, "tax", mark, cents)
    if taxes:
        explicit = [t for t in taxes if re.match(r"total", t[2].source_text, re.I)]
        if explicit:
            fields["tax"] = explicit[-1][2]
        elif len(taxes) == 1:
            fields["tax"] = taxes[0][2]
        else:  # GST + PST, or several VAT rates: the tax is their sum
            f = taxes[0][2]
            boxes = [t[2].bbox for t in taxes if t[2].page == f.page]
            fields["tax"] = Field(
                parse.canonical(sum((t[1] for t in taxes), Decimal(0))), round(min(t[2].confidence for t in taxes) * 0.9, 3),
                f.page, [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)],
                " + ".join(t[2].source_text for t in taxes))
            if doc_type == "receipt":
                fields["tax"].confidence = min(fields["tax"].confidence, 0.7)  # the same tax is often printed twice
    total = Decimal(fields["total"].value) if "total" in fields else None
    gross = sum((n + t for n, t, *_ in rates), Decimal(0))
    if rates and (total is None or abs(gross - total) > Decimal("0.05")):
        # The table's own sum, printed somewhere else on the page, is the total even without a label we know.
        used = {id(row[2]) for row in rates}
        for line in reversed(all_lines):
            for seg in line.segments:
                if id(seg) not in used and (hit := next((m for m in parse.money(seg.text, mark) if m[0] == gross), None)):
                    box, ocr = evidence(words_at(seg, hit[1], hit[2]), seg.page)
                    fields["total"], total = Field(parse.canonical(gross), round(0.9 * ocr, 3), seg.page.number, box, seg.text[:200]), gross
    if rates and total and abs(gross - total) <= Decimal("0.05"):
        if "subtotal" not in fields:
            net, _, seg, a, b = rates[0]
            box, ocr = evidence(words_at(seg, a, b), seg.page)
            fields["subtotal"] = Field(parse.canonical(sum((r[0] for r in rates), Decimal(0))), round(0.97 * ocr, 3), seg.page.number, box,
                                       seg.text[:200])
        # The table accounts for the whole total, so its tax is better evidence than any single line.
        _, _, seg, a, b = rates[0]
        box, ocr = evidence(words_at(seg, a, b), seg.page)
        fields["tax"] = Field(parse.canonical(sum((r[1] for r in rates), Decimal(0))), round(0.97 * ocr, 3), seg.page.number, box,
                              " + ".join(r[2].text[r[3]:r[4]].strip() for r in rates))
    stated = amount_lines(tail, "subtotal", mark, cents)
    if total and len({t[1] for t in stated}) > 1:  # "Sub Total" printed after the tax, beside "Total Exclusive"
        rest = [Decimal(fields[k].value) if k in fields else Decimal(0) for k in ("discount", "tax", "shipping")]
        if fits := next((t for t in stated if t[1] - rest[0] + rest[1] + rest[2] == total), None):
            fields["subtotal"] = fits[2]
    _settle(fields, amount_lines(tail, "subtotal", mark, cents), taxes, totals)
    _after_commission(fields, tail, totals, mark)
    return fields


COMMISSION = re.compile(r"\bcommission\b|\ballowance\b|\b(?:agency|trade)\s+discount\b", re.I)


def _after_commission(fields: dict[str, Field], lines: list[Line], totals: list, mark: str) -> None:
    """Gross, less a commission or allowance that is kept back, is what is owed: "Total 11,100.00, commission 1,665.00, net due 9,435.00"."""
    printed = [(v, s, a, b) for ln in lines for s in ln.segments for v, a, b in parse.money(s.text, mark) if _is_amount(s.text[a:b], False)]
    for line in lines:
        if not COMMISSION.search(line.text):
            continue
        for less, seg, a, b in [x for x in printed if x[1] in line.segments and x[0]]:
            for owed in sorted(totals, key=lambda t: -t[1]):
                if gross := next((x for x in printed if x[0] == owed[1] + abs(less) and x[1] not in owed[3].segments and x[1] not in line.segments), None):
                    def field(s: Segment, start: int, end: int, value: Decimal) -> Field:
                        box, ocr = evidence(words_at(s, start, end), s.page)
                        return Field(parse.canonical(abs(value)), round(0.95 * ocr, 3), s.page.number, box, s.text[:200])
                    fields["total"], fields["discount"] = owed[2], field(seg, a, b, less)
                    fields["subtotal"] = field(gross[1], gross[2], gross[3], gross[0])
                    fields.pop("tax", None)
                    for final in totals:  # a tax charged on what is left: "Net due 7,922.00, 7.875% 623.86, amount due 8,545.86"
                        if final[1] <= owed[1] or final[1] == gross[0]:
                            continue
                        fields["total"] = final[2]
                        if tax := next((x for x in printed if x[0] == final[1] - owed[1]), None):
                            fields["tax"] = field(tax[1], tax[2], tax[3], tax[0])
                    return


def _settle(fields: dict[str, Field], subtotals: list, taxes: list, totals: list) -> None:
    """The labels chosen first do not add up. If exactly one total printed on the page does, with a net amount and a tax also printed, it is the total."""
    def value(name: str) -> Decimal:
        return Decimal(fields[name].value or 0) if name in fields else Decimal(0)
    if "total" not in fields or not taxes:
        return
    less, more = value("discount"), value("shipping")
    apart = "subtotal" not in fields or fields["subtotal"].bbox != fields["total"].bbox
    if "subtotal" in fields and apart and min(abs(value("subtotal") - d + value("tax") + more - value("total")) for d in (0, less)) <= Decimal("0.01"):
        return
    fits = [(s, x, t) for s, x, t in product(subtotals, taxes, totals) if x[1] > 0 and s[1] > x[1] and s[3] is not t[3] and x[3] is not t[3]
            and s[1] + x[1] + d_more(less, more, s, x, t) == t[1]]
    if len({(s[1], x[1], t[1]) for s, x, t in fits}) == 1:
        fields["subtotal"], fields["tax"], fields["total"] = (part[2] for part in fits[0])


def d_more(less: Decimal, more: Decimal, s: tuple, x: tuple, t: tuple) -> Decimal:
    """What lies between net plus tax and the total: nothing, the shipping, or the discount."""
    gap = t[1] - s[1] - x[1]
    return gap if gap in (Decimal(0), more, -less, more - less) else Decimal(0)


# --- line items ----------------------------------------------------------------------------------

COLUMNS = (
    ("unit_price", r"\b(?:netto|einzel|st[üu]ck)-?preis\b|\beinzel\b|\bpreis\b|\bprix\s+unit\w*|\bp\.?\s?u\.?(?:\s+ht)?(?=\s|$)|net\s*price|preço|preco|p\.?\s*unit\w*|"
        r"unit\s*(?:price|cost|rate)|price\s*(?:/|per)\s*unit|\brate\b|\bprice\b|\beach\b|unit\s*\(?[$€£]"),
    ("ignore", r"\bgross(?:\s*(?:worth|amount|value))?\b|\bum\b|\bccy\b|\bforeign\s+am\w*"),
    ("amount", r"\bnetto(?:betrag|wert)\b|\bgesamt(?:preis|betrag)?\b|\bsumme\b|\bbetrag\b|\bmontant\b(?:\s+h\.?t)?|net\s*worth|\bvalor\b|line\s*total|\bamount\b|ext(?:ended|"
        r"\.)?\s*(?:price|amount)?\b|\bnet\b(?:\s*(?:amount|value))?|\btotal\b"),
    ("quantity", r"\bmenge\b|\banzahl\b|\bquantit[ée]\b|\bqt[ée]\b|\bqty\b\.?|\bquantity\b|\bquant\w*|\bqtd\w*|\bhours\b|\bhrs\b|\bunits?\b"),
    ("ignore", r"\bsteuersatz\b|\b(?:ust|mwst|umsatzsteuer|tva)\b|^pos(?:ition)?\.?$|^nr\.?$|\bart(?:ikel)?-?(?:nr|nummer)\b\.?|\beinheit\b|\bunit[ée]\b|\b(?:tax|vat|gst|"
        r"discount|disc)\b|^#$|\bs(?:/|\.)?no\b|\bsku\b|\bcode\b|\bitem\s*(?:no|#|code|number)|\buom\b|^date$|^part\b"),
    ("description", r"\bbeschreibung\b|\b(?:artikel)?bezeichnung\b|\bprodukt\b|\bartikel\b|\bleistung\b|\bd[ée]signation\b|\blibell[ée]\b|\bdescription\b|\bitems?\b|"
        r"\bproducts?\b|\bservices?\b|\bdetails\b|\bparticulars\b|\bactivity\b|\barticle\b|\bdescri[çc][ãa]o\b|\bartigos?\b|\bdesignação\b"),
)
END_OF_TABLE = re.compile(r"^\W*(?:the\s+)?(?:zwischensumme|summe\b|gesamt|netto(?:summe|betrag)|brutto|zzgl|umsatzsteuer|mwst|ust\b|zahlungsbeding|tva\b|sub[\s_-]*total|"
    r"total|grand\s+total|net\s+(?:amount|total)|amount\s+due|balance|discount|"
                          r"(?:sales\s+)?tax\b|vat\b|gst\b|shipping|freight|delivery\s+(?:fee|charge)|notes?\b|payment|bank\s+details|"
                          r"terms|thank\s+you)", re.I)
SUM_LABEL = re.compile(r"^\W*(?:sub\s*-?\s*total|net\s+total|total\s+due|amount\s+due|zwischensumme|nettobetrag)\W*$", re.I)
FURNITURE = re.compile(r"^\W*(?:page\s+\d+|continued|carried\s+forward|brought\s+forward)|\bpage\s+\d+\s*(?:of|/)\s*\d+", re.I)


def header_of(line: Line) -> list[tuple[str, Segment]] | None:
    """The table columns named on this line, or None if it is not a table header."""
    cols: list[tuple[str, Segment]] = []
    unknown = 0
    for seg in line.segments:
        if re.search(r"\d", seg.text):
            return None
        # Match inside the segment too: a tight layout or a noisy scan can join two headings.
        taken: list[tuple[int, int, str]] = []
        for kind, rx in COLUMNS:
            for m in re.finditer(rx, seg.text, re.I):
                if not any(m.start() < e and s < m.end() for s, e, _ in taken):
                    taken.append((m.start(), m.end(), kind))
        used = 0
        for s, e, kind in sorted(taken):
            words = words_at(seg, s, e)
            used += len(words)
            if cols and cols[-1][0] == kind and cols[-1][1].words[-1] in seg.words:
                cols[-1] = (kind, Segment(cols[-1][1].words + words, seg.page))  # "Price each"
            else:
                cols.append((kind, Segment(words, seg.page)))
        unknown += len(seg.words) - used
    kinds = {k for k, _ in cols if k != "ignore"}
    if unknown <= max(1, len(cols) // 2) and ({"description", "amount"} <= kinds or len(kinds) >= 3):
        return cols
    return None


def beside_table(line: Line, cols: list[tuple[str, Segment]]) -> tuple[Line | None, Line | None]:
    """Split a row from text in a separate column to the left of the table."""
    left = min(s.x0 for _, s in cols) - 2 * line.segments[0].height
    outer = [s for s in line.segments if s.x1 < left]
    inner = line.segments[len(outer):]
    if not outer or inner and not any(re.search(r"[A-Za-z]{3}", s.text) for s in inner):
        return line, None  # nothing there, or it is the description under a centred heading
    return Line(inner, line.page) if inner else None, Line(outer, line.page)


def read_items(lines: list[Line], mark: str, doc_type: str) -> tuple[list[Item], int, list[Line]]:
    """Return line items, the index of the first line after them, and text found beside the table."""
    start = next((i for i, ln in enumerate(lines) if header_of(ln)), None)
    if start is None:
        return (*_receipt_items(lines, mark), []) if doc_type == "receipt" else ([], 0, [])
    cols = header_of(lines[start])
    beside: list[Line] = [ln for ln in [beside_table(lines[start], cols)[1]] if ln]
    items: list[Item] = []
    end = start + 1
    misses = 0
    for i in range(start + 1, len(lines)):
        line = lines[i]
        if items and TAX_TABLE.search(line.text) and not re.search(r"desc|\bqty|quant|\bitem", line.text, re.I):
            end = i
            break
        if header := header_of(line):
            cols = header
            continue
        if FURNITURE.search(line.text):
            continue
        line, outer = beside_table(line, cols)
        if outer:
            beside.append(outer)
        if line is None:
            continue
        if ends_table(lines, i) and not _looks_like_item(line, cols, mark):
            # A total repeated at the foot of each page: the table resumes under the next header.
            if any(header_of(ln) for ln in lines[i + 1:] if ln.page.number > line.page.number):
                continue
            end = i
            break
        item = _row(line, cols, mark)
        if outer:
            recover_quantity(item, outer, mark)  # first column, set aside because its heading was not recognized
        if item.amount or (item.unit_price and item.quantity):
            items.append(item)
            end, misses = i + 1, 0
        elif item.description and items and not item.quantity and line.page is lines[i - 1].page \
                and line.y0 - lines[i - 1].y1 < 1.2 * line.segments[0].height:
            items[-1].description = f"{items[-1].description or ''} {item.description}".strip()
        else:
            misses += 1
            if misses > 3 and items:
                break
    return items, end if items else start + 1, beside


def ends_table(lines: list[Line], i: int) -> bool:
    """Whether line i starts the totals. "Delivery charge" above a subtotal is a product, not a total."""
    if any(SUM_LABEL.match(s.text) for s in lines[i].segments[1:]):
        return True  # payment details stand to the left of the totals
    if not (m := END_OF_TABLE.search(lines[i].segments[0].text)):
        return False
    if re.search(r"discount|tax|vat|gst|shipping|freight|delivery", m[0], re.I):
        return not any(re.match(r"\W*(?:sub\s*-?\s*total|net\s+(?:amount|total)|total\s+ex)", ln.segments[0].text, re.I)
                       for ln in lines[i + 1:])
    return True


def _looks_like_item(line: Line, cols: list[tuple[str, Segment]], mark: str) -> bool:
    """A product may be called "Delivery charge" or "Discount card": it still has a price and quantity."""
    row = _row(line, cols, mark)
    return bool(row.quantity and row.unit_price and row.amount)


UNIT = re.compile(r"(?<=\d)\s*(?:each|ea|pcs?|hrs?|units?|und|uni|kg)\b\.?\s*$", re.I)


def _row(line: Line, cols: list[tuple[str, Segment]], mark: str) -> Item:
    cells: dict[str, list[str]] = {}
    text_right = min((s.x0 for k, s in cols if k != "description" and any(
        d.x0 < s.x0 for kk, d in cols if kk == "description")), default=1e9)
    for seg in line.segments:
        plain = UNIT.sub("", seg.text)
        numeric = re.fullmatch(r"[\s$€£₹¥()\-–.,\dA-Z%']*\d[\s$€£₹¥()\-–.,\dA-Z%'xX]*", plain) and \
            not re.search(r"[A-Z]{4,}|[A-Z]\d|\d[A-Z]", plain.replace("USD", "").replace("EUR", ""))
        if not numeric and seg.x0 < text_right:
            cells.setdefault("description" if any(k == "description" for k, _ in cols) else "ignore", []).append(seg.text)
            continue
        # Numbers align with their header's right edge, text with its left edge: take the closest of the two.
        kind = min(cols, key=lambda c: min(abs(seg.x1 - c[1].x1), abs(seg.x0 - c[1].x0),
                                           abs((seg.x0 + seg.x1) - (c[1].x0 + c[1].x1)) / 2))[0]
        cells.setdefault(kind, []).append(seg.text)

    def value(kind: str) -> str | None:
        found = [v for t in cells.get(kind, []) for v, _, _ in parse.money(re.sub(r"(?<=\d)\s*(?:hrs?|pcs?|each|ea|units?|und|uni|kg|x)\b", "", t, flags=re.I), mark)]
        return parse.canonical(found[-1]) if found else None

    quantity = value("quantity")
    if quantity:
        quantity = quantity.rstrip("0").rstrip(".")
    price, amount = value("unit_price"), value("amount")
    item = Item(" ".join(cells.get("description", [])) or None, quantity, price, amount, line.page.number)
    recover_quantity(item, line, mark)
    return item


def recover_quantity(item: Item, line: Line, mark: str) -> None:
    """The quantity heading was unreadable. A number on the row that explains the amount exactly is the quantity."""
    if item.quantity or not (item.unit_price and item.amount and Decimal(item.unit_price)):
        return
    for seg in line.segments:
        for v, a, b in parse.money(seg.text, mark):
            if a == 0 and b == len(seg.text) and v > 0 and abs(v * Decimal(item.unit_price) - Decimal(item.amount)) <= Decimal("0.01"):
                item.quantity = f"{v.normalize():f}"


RECEIPT_ROW = re.compile(r"^(?:(\d{1,3}(?:\.\d{1,3})?)\s*[xX@]?\s+)?(.*[A-Za-z]{2}.*?)(?:\s+[xX×]\s?(\d{1,3}(?:\.\d{1,3})?))?$")


def _receipt_items(lines: list[Line], mark: str) -> tuple[list[Item], int]:
    items, end = [], 0
    for i, line in enumerate(lines):
        if ends_table(lines, i):
            if items:
                return items, i
            continue
        last = line.segments[-1]
        found = parse.money(last.text, mark)
        if len(line.segments) < 2 or not found or found[-1][2] < len(last.text.rstrip()) - 2 or \
                not re.search(r"[.,]\d{2}\b", last.text):
            continue
        text = " ".join([s.text for s in line.segments[:-1]] + ([last.text[:found[-1][1]].strip()] if found[-1][1] else []))
        m = RECEIPT_ROW.match(text.strip())
        if not m or parse.dates(text):
            continue
        qty = m[1] or m[3]
        items.append(Item(m[2].strip(), qty, None, parse.canonical(found[-1][0]), line.page.number))
        end = i + 1
    return items, end


# --- vendor and currency -------------------------------------------------------------------------

COMPANY = re.compile(r"\b(?:inc|llc|l\.l\.c|ltd|limited|gmbh|corp|corporation|co|company|plc|llp|s\.?a\.?r?\.?l?|b\.?v|pty|ag|oy|ab|"
                     r"group|partners|associates|services|solutions|supplies|supply|studio|consulting|industries|logistics|"
                     r"sdn\.?\s*bhd|bhd|[s5]/b|mart|enterprise|lda|unipessoal|s\.?r\.?l|s\.?p\.?a|s\.?l|kg|n\.?v|"
                     r"systems|foods|cafe|café|market|store|restaurant|hotel|pharmacy|bakery|traders|trading|works|labs|agency)\b\.?", re.I)
LEGAL = re.compile(r"(?:\b(?:5/b|inc|llc|ltd|limited|gmbh|corp|plc|llp|b\.?v|ag|bhd|s/b|lda|s\.?r\.?l|s\.?p\.?a|kg|n\.?v)\b|\bs\.a\b)\.?\W*(?:\(|$)", re.I)
ADDRESS = re.compile(r"\b(?:street|road|avenue|suite|floor|jalan|jln|lorong|taman|persiaran|kampung|rua|r\.|av\.?|avenida|largo|pra[çc]a|"
                     r"travessa|estrada|rue|stra(?:ss|ß)e|via|calle)\b", re.I)
NOT_NAME = re.compile(r"^\W*(?:name|account|details|firma|supplier|vendor|seller|lieferant|verk[äa]ufer|vendeur|fournisseur|"
                      r"[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b.*)\W*$|\b(?:inv|no|nr|ref|"
    r"reference|\w*nummer|gln|duns|adresse|anschrift|\w*rechnung\w*|gutschrift|herrn?|frau|seite|datum|kundennummer|invoice|receipt|purchase\s+order|credit\s+(?:note|memo)|"
    r"bill(?:ed)?\s+to|ship\s+to|date|page|tel|phone|fax|"
                      r"email|total|amount|balance|due|statement|number|original|copy|customer|thank|welcome|www|vat|abn|tax|gst|terms|qty|"
                      r"fac?tura|factuur|summary|uhr|recibo|rechnung|facture|talão|nif|nipc|contribuinte|contrib|morada|cliente|apelido|telefone|telef|tlm|cap\.?\s*social|matr[íi]cula|"
                      r"table|cashier|staff|hrs|hours|welcome|united\s+kingdom|germany|france|switzerland|netherlands|belgium|austria|ireland|spain|"
                      r"italy|portugal|malaysia|namibia|zambia|south\s+africa|member|segunda\s+via|2\W*\s*via|"
                      r"description|order|p\.?o\.?\s+box|sold\s+to|sub\s*total|net|discount|shipping)\b|@|https?:|^\W*\d|:$|\d{4,}|\.com\b", re.I)
# What can follow a name on its line: a title run into it, or a registration number.
AFTER_NAME = re.compile(r"(?<=.{4})(?:\s*(?:TAX\s*)?INVOICE|\s*[(\[]\s*(?:(?:co|reg|company)\W[^)]*)?[A-Z]{0,2}\d[\w\s-]{3,}[)\]]?)\s*$")
SELLER = re.compile(r"^\W*(?:(?:invoice\s+|bill\s+)?from|vendor|supplier|seller|sold\s+by|issued\s+by|"
                    r"(?:please\s+)?remit(?:tance)?\s+(?:to|address)|(?:please\s+)?(?:send|mail|make)\s+payments?\s+to|payable\s+to|billed\s+by|"
                    r"verk[äa]ufer|lieferant|rechnungssteller|vendeur|fournisseur|make\s+(?:all\s+)?(?:checks|cheques)\s+payable\s+to|"
                    r"account\s+holder|beneficiary|titulaire\s+du\s+compte|kontoinhaber)\b\s*(?:name|details)?\s*:?\s*", re.I)
BUYER = re.compile(r"^\W*(?:in\s+account(?:\s+with)?|k[äa]ufer|rechnungsempf[äa]nger|leistungsempf[äa]nger|warenempf[äa]nger|"
    r"acheteur|destinataire|factur[ée]\s+[àa]|nome|apelido|cliente|kunde|"
    r"bill(?:ed|ing)?[\s_]+(?:to|address)|ship(?:ping)?[\s_]+(?:to|address)|sold[\s_]+to|invoice\s+to|customer|client|guest|advertiser|deliver\s+to|attention|attn|buyer|"
    r"factuuradres|afleveradres|klant|to)\b\s*:?", re.I)


# Words that forms are made of. A text with nothing else in it names a box on the form, not a company.
FORM_WORDS = frozenset("""account accounts acct address advertiser agency agreement amount and approved area attention authorized balance bank bill billing booking branch brand
buyer calendar cash category charge charges check code commercial contact contract cost cost-center currency customer date deal delivery demo
department description detail details due duplicate estimate executive for from gross group handling id info information instructions invoice invoices
item items job line location manager method mode month name national net no number of office official order original page paid payable payment
payments period person phone po price product project property purchase quantity rate reference region remarks remit remittance rep representative
reprint revised rooms sales salesperson schedule send service services ship shipping special statement status subject summary supplier tax taxable
terms the to total type unit units vendor via your""".split())


def _own_words(name: str) -> str:
    """What is left of a company's name without its legal form."""
    return re.sub(r"[^a-z0-9]", "", LEGAL.sub("", name).lower())


CONTACT = re.compile(r"^\W*(?:attention|attn|to)\b", re.I)  # says who opens the letter, not which company is the customer


def _names_a_box(text: str) -> bool:
    """Whether what stands to the right of this text belongs to it, and is not the sender's name. A title ("Tax invoice") names nothing."""
    words = re.findall(r"[a-z]+", text.lower())
    if not words or not set(words) - {"invoice", "tax", "official", "original", "copy", "duplicate", "statement", "page", "reprint"}:
        return False
    return all(w in FORM_WORDS for w in words) or bool(re.search(r"\b(?:advertiser|customer|client|bill\s+to|ship\s+to)\W*$", text, re.I))


def read_vendor(lines: list[Line], doc_type: str) -> Field | None:
    everything = " ".join(ln.text for ln in lines).lower().replace("-", "")  # harbour-supplies.example is Harbour Supplies
    page1 = [ln for ln in lines if ln.page.number == lines[0].page.number]
    heights = sorted(s.height for ln in page1 for s in ln.segments)
    typical = heights[len(heights) // 2]
    known: set[int] = set()  # letterheads whose name is also in a web or email address on the page
    options: list[tuple[float, float, Segment, int, int]] = []  # rank score, confidence, segment, start, end

    def add(score: float, conf: float, seg: Segment, start: int = 0) -> None:
        if seg.text.rstrip().endswith(":"):
            return  # the label of a box: "Coop:   No"
        text = AFTER_NAME.sub("", seg.text[start:]).strip(" ,:-")
        text = re.sub(r"(?<=\w{3})\s+(?:advertiser|customer|client|agency|invoice)$", "", text, flags=re.I)  # the label of the next column
        if not _own_words(text) or len(re.findall(r"[^\W\d_]", text)) < 3 or len(text) > 80 or not re.search(r"[A-Za-z]{2}", text) or \
                (ADDRESS.search(text) and not LEGAL.search(text)) or (NOT_NAME.search(text) and not (LEGAL.search(text) and re.match(r"\W*\d{1,3}\s+[A-Z]", text))):
            return
        if len(text) < 24 and re.search("i.?.?.?n.?.?.?v.?.?.?o.?.?.?i.?.?.?c.?.?.?e", _own_words(text)) and "invoice" not in text.lower():
            return  # "DUPLICATE" printed over "INVOICE"
        if all(w in FORM_WORDS for w in re.findall(r"[a-z]+", text.lower())) and not LEGAL.search(text):
            return  # "Agency Code", "Remit Address"
        letters = text.split()
        if len(letters) > 3 and len("".join(letters)) < 2 * len(letters) and NOT_NAME.search("".join(letters)):
            return  # a heading set in widely spaced letters: "I N VOIC E"
        if "|" in text:
            conf = min(conf, 0.5)  # a ruled line read as a letter: the rest is likely misread too
        offset = seg.text.index(text, start)
        options.append((score, conf, seg, offset, offset + len(text)))

    for li, line in enumerate(lines):
        for si, seg in enumerate(line.segments):
            if (m := SELLER.match(seg.text)) and not (m.end() < len(seg.text) and ":" not in m[0] and not _own_words(seg.text[m.end():])):  # "Supplier Ltd" is a name
                bank = bool(re.search("holder|benefic|titulaire|inhaber", m[0], re.I))  # often the owner's own name
                bonus = 2 if bank else 3.5 if re.search("remit|pay", m[0], re.I) else 5
                if m.end() < len(seg.text):
                    add(bonus + 1, 0.8 if bank else 0.95, seg, m.end())
                elif si + 1 < len(line.segments) and not BUYER.match(line.segments[si + 1].text):
                    add(bonus, 0.8 if bank else 0.93, line.segments[si + 1])
                if m.end() >= len(seg.text):  # the label stands alone: the name is the next text under it
                    under = [o for b in lines[li + 1:li + 4] if b.page is seg.page and b.y0 - seg.y1 < 3 * seg.height
                             for o in b.segments if abs(o.x0 - seg.x0) < 4 * seg.height]
                    named = next((b.segments[si2 + 1] for b in lines[li + 1:li + 5] if b.page is seg.page for si2, o in enumerate(b.segments[:-1])
                                  if re.fullmatch(r"(?:company\s+)?(?:name|firma|nom)\s*:?", o.text.strip(), re.I) and abs(o.x0 - seg.x0) < 4 * seg.height), None)
                    if named:
                        add(bonus + 1, 0.93, named)
                    elif under:
                        add(bonus + 0.5, 0.93, under[0])

    if doc_type != "purchase_order":  # on an order the letterhead is the buyer, so only a label will do
        buyer: list[Segment] = []
        for li, line in enumerate(page1):
            top = 1 - line.y0 / line.page.height
            if top < 0.55:
                break
            for before, seg in zip([None, *line.segments], line.segments, strict=False):
                if before and _names_a_box(before.text):
                    continue  # the value of a labelled box: "Advertiser   Avacy Initiatives, Inc."
                if doc_type == "receipt" and (li > 7 and not LEGAL.search(seg.text) or re.search(r"\d[.,]\d{2}\b", line.text)):
                    continue  # by now these are the goods
                if BUYER.match(seg.text) and not SELLER.match(seg.text):
                    buyer.append(seg)
                    continue
                if any(abs(seg.x0 - b.x0) < 3 * b.height and seg.y0 - b.y1 < 7 * b.height for b in buyer):
                    continue  # part of the customer's address
                score = 2.0 * (top - 0.5) + (1.5 if COMPANY.search(seg.text) else 0)
                score += min(2.0, max(0.0, seg.height / typical - 1) * 2)
                key = re.sub(r"[^a-z0-9]", "", COMPANY.sub("", seg.text).lower())
                first = re.sub(r"[^a-z0-9]", "", (seg.text.split() or [""])[0].lower())
                key = first if len(first) > 4 and "@" + first in everything.replace(" ", "") else key
                if len(key) > 3 and re.search(r"(?:@|www\.|//)[\w.-]*" + re.escape(key[:8]), everything.replace(" ", "")):
                    known.add(id(seg))
                    score += 2  # the name matches the web or email domain printed on the page
                if li == 0:
                    score += 0.7
                if doc_type == "receipt" and li < 4:
                    score += 0.8 - 0.2 * li  # the shop's name is at the very top of its receipts
                if LEGAL.search(seg.text):
                    score += 0.8
                add(score, min(0.95, 0.62 + 0.09 * score), seg)
    if doc_type not in ("purchase_order", "receipt"):
        squeezed = everything.replace(" ", "")
        for line in lines:  # "All services are sold by Acme Inc.", or a letterhead at the foot that matches the web address
            for seg in line.segments:
                if m := re.search(r"\bsold\s+by\s+(?=[A-Z])", seg.text):
                    add(4.5, 0.9, seg, m.end())
                name = re.split(r"\s+[-–|·•]\s+", seg.text)[0]
                key = _own_words(name)
                if LEGAL.search(name) and not BUYER.match(name) and len(name) < 50 and len(key) > 5 and re.search(r"(?:@|www\.|//)[\w.-]*" + re.escape(key[:14]), squeezed) and \
                        not any(b.x0 - 5 < seg.x0 < b.x1 + 5 and 0 < seg.y0 - b.y1 < 7 * b.height and b.page is seg.page for ln in lines for b in ln.segments
                                if BUYER.match(b.text) and not SELLER.match(b.text)):
                    options.append((6, 0.8, seg, 0, len(name)))  # never enough on its own: the address can be the customer's
                    known.add(id(seg))
    if not options:
        return None
    options.sort(key=lambda o: -o[0])
    score, conf, seg, a, b = options[0]
    rivals = [o for o in options[1:] if o[2].text[o[3]:o[4]].lower() != seg.text[a:b].lower()]
    if rivals and score - rivals[0][0] < 0.4:
        conf = min(conf, 0.7)  # too close to call
    if doc_type != "receipt" and score < 5 and id(seg) not in known and not any(
            BUYER.match(s.text) and not SELLER.match(s.text) and not CONTACT.match(s.text) for ln in lines for s in ln.segments):
        # Nothing says which of the names is the customer, so this may be the customer. A person decides.
        conf = min(conf, 0.75)
    box, ocr = evidence(words_at(seg, a, b), seg.page)
    if seg.page.ocr and score < 5 and not LEGAL.search(seg.text[a:b]):
        # On a scan, a logo or a stray line can look like a name. Without a company form, a label or a matching web
        # address it stays unconfirmed, until a person has approved a document from this supplier.
        conf = min(conf, 0.8)
    return Field(seg.text[a:b], round(conf * ocr, 3), seg.page.number, box, seg.text)


COUNTRIES: tuple[tuple[str, str], ...] = (  # printed evidence of where a document is from, and the currency used there
    ("MYR", r"\bsdn\.?\s*bhd\b|\bmalaysia\b|\bkuala\s+lumpur\b|\bselangor\b|\bjohor\b"),
    ("NAD", r"\.com\.na\b|\+\s?264\b|\bnamibia\b|\bwindhoek\b"), ("ZMW", r"\.co\.zm\b|\+\s?260\b|\bTPIN\b|\bzambia\b|\blusaka\b"),
    ("ZAR", r"\.co\.za\b|\+\s?27\b|\bsouth\s+africa\b"),
    ("EUR", r"\bNIF\b|\bNIPC\b|\bcontribuinte\b|\bportugal\b|\blisboa\b|\bUSt-?Id|\bdeutschland\b|\bpartita\s+iva\b"),
    ("IDR", r"\bNPWP\b|\bindonesia\b|\bjakarta\b"), ("INR", r"\bGSTIN\b|\bindia\b"), ("GBP", r"\.co\.uk\b|\+\s?44\b|\bunited\s+kingdom\b"),
    ("AUD", r"\bABN\b|\baustralia\b|\.com\.au\b"), ("CAD", r"\bHST\b|\bcanada\b|\b[A-Z]\d[A-Z]\s?\d[A-Z]\d\b"),
    ("NZD", r"\bnew\s+zealand\b|\bNZBN\b"), ("SGD", r"\bsingapore\b"),
    ("USD", r"\b[A-Z]{2}\s+\d{5}(?:-\d{4})?\b|\bUSA\b|\bunited\s+states\b|\bsales\s+tax\b|\bEIN\b"),
)
DAY_FIRST = {"EUR", "GBP", "AUD", "NZD", "INR", "MYR", "SGD", "IDR", "ZAR", "NAD", "ZMW", "BWP", "KES", "BRL", "MXN", "THB", "VND"}
DOLLARS = {"AUD", "CAD", "NZD", "SGD", "USD", "NAD"}
MONEY_LINE = re.compile(r"\b(?:sub\s*-?\s*)?tota(?:l|is)\b|\bamount\s+(?:due|payable)\b|\bbalance\s+due\b", re.I)


def home_currency(text: str, among: set[str] | None = None) -> str | None:
    """The currency of the country the document is evidently from; None when nothing or more than one fits."""
    # Case matters only for postcodes and state codes, which are always capitals.
    hits = {c for c, rx in COUNTRIES if (among is None or c in among) and re.search(rx, text, 0 if c in ("USD", "CAD") else re.I)}
    if "USD" not in hits and (among is None or "USD" in among) and re.search(r"(?i)\bunited\s+states\b|\bsales\s+tax\b", text):
        hits.add("USD")
    return hits.pop() if len(hits) == 1 else None


def read_currency(lines: list[Line], total: Field | None) -> Field | None:
    text = "\n".join(ln.text for ln in lines)

    def at(rx: re.Pattern, value: str, conf: float, where: list[Line]) -> Field:
        for line in reversed(where):  # evidence from the totals is the most convincing
            for seg in line.segments:
                if m := rx.search(seg.text):
                    box, ocr = evidence(words_at(seg, m.start(), m.end()), seg.page)
                    return Field(value, round(conf * ocr, 3), seg.page.number, box, seg.text)
        return Field(value, round(conf, 3), lines[0].page.number, None, None)

    stated = re.compile(r"(?:(?:invoice|document|rechnungs|billing)[\s-]*)?(?:currency|w[äa]hrung|devise|moneda|valuta)\s*:?\s*(" + "|".join(parse.CODES) + r")\s*$", re.I)
    named: Field | None = None
    for line in lines:
        for i in range(len(line.segments)):
            if m := stated.match(re.sub(r"[\s:]+", " ", line.text if i == 0 else " ".join(s.text for s in line.segments[i:]))):
                named = at(re.compile(rf"\b{m[1]}\b"), m[1].upper(), 0.97, [line])
                break
        if named:
            break

    # The total says which currency is owed; a line item, or a sum before conversion, may be in another one.
    beside = [ln for ln in lines if total and total.bbox and ln.page.number == total.page and
              abs(ln.y0 / ln.page.height - total.bbox[1]) < 0.006]
    if named:
        owed = {c for ln in beside for c in parse.CODE_RE.findall(ln.text)} | {
            parse.SYMBOLS[m[0]] for ln in beside for s in ln.segments for m in parse.SYMBOL_RE.finditer(s.text) if m[0] in parse.SYMBOLS}
        if owed <= {named.value}:
            return named
        # "Currency: USD" and a total in rand: the total decides, and a person looks.
    for where in (beside, [ln for ln in lines if MONEY_LINE.search(ln.text)], lines):
        found = [c for ln in where for c in parse.CODE_RE.findall(ln.text)]
        found += [parse.SYMBOLS[m[0]] for ln in where for s in ln.segments for m in parse.SYMBOL_RE.finditer(s.text) if m[0] in parse.SYMBOLS]
        if found:
            top = max(sorted(set(found)), key=found.count)
            signs = [re.escape(k) for k, v in parse.SYMBOLS.items() if v == top]
            return at(re.compile(rf"\b{top}\b" + "".join("|" + k + (r"(?=\.?\s?\d)" if k.isalpha() else "") for k in signs)), top,
                      0.97 if len(set(found)) == 1 and not named else 0.7, where)
    if "$" in text:  # a plain "$" is several currencies: say which only when the page has other evidence
        home = home_currency(text, DOLLARS)
        return at(re.compile(r"\$"), home or "USD", 0.9 if home else 0.6, lines)
    if re.search(r"(?<![\w.,/-])K\s?\d[\d,]*\.\d\d\b", text) and home_currency(text) == "ZMW":
        return at(re.compile(r"\bK\s?\d"), "ZMW", 0.95, lines)
    if re.search(r"\beuros?\b", text, re.I):
        return at(re.compile(r"\beuros?\b", re.I), "EUR", 0.95, lines)
    # No currency is printed. Where the document is from suggests one; it stays unconfirmed, so a person checks it.
    home = home_currency(text)
    return at(re.compile(dict(COUNTRIES)[home], re.I), home, 0.6, lines) if home else None


# --- entry point ---------------------------------------------------------------------------------

def extract(pages: list[Page], custom: Sequence[CustomSpec] = ()) -> Extraction:
    lines = [ln for p in pages for ln in layout(p)]
    kind = classify(lines)
    result = Extraction(doc_type=kind, extractor=NAME)
    if kind in ("bank_statement", "financial_report"):
        result.notes.append(Note("unsupported_type", "Fields are not extracted from this type of document yet. "
                                 "Enter the values by hand, or keep the file for reference."))
        return result

    text = "\n".join(ln.text for ln in lines)
    mark, order = parse.decimal_mark(text), parse.date_order(text)
    result.items, table_end, beside = read_items(lines, mark, kind)
    f = result.fields

    # Labels in the item table ("Item No", "Unit price") are not labels of the document.
    if result.items:
        header = next((i for i, ln in enumerate(lines) if header_of(ln)), table_end)
        outside = lines[:header] + beside + lines[table_end:]
    else:
        outside = lines

    f.update(read_amounts(lines, mark, table_end, kind))
    f["currency"] = read_currency(lines, f.get("total"))
    if f["currency"] and order is None:
        # The currency's home convention. CAD and unproven dollars stay undecided and go to review.
        code = f["currency"].value
        settled = f["currency"].confidence > 0.75 or home_currency(text) == code
        order = ("mdy" if code == "USD" else "dmy" if code in DAY_FIRST else None) if settled else None
        inferred = order is not None
    else:
        inferred = False
    f["vendor_name"] = read_vendor(outside, kind)

    number_labels = LABELS["po_number"] + [rf"\border\s*{NUM_WORD}"] if kind == "purchase_order" else LABELS["invoice_number"]
    f["invoice_number"] = find_labelled(outside, number_labels, read_id, _not_own_number if kind != "purchase_order" else None)
    if kind != "purchase_order":
        f["invoice_number"] = _series_number(outside) or f["invoice_number"] or _titled_number(outside)
        if not f["invoice_number"] and (other := find_labelled(outside, FALLBACK_NUMBER, read_id, _not_own_number)):
            # An order, a reference or a bare "No." is offered, and never passes as the invoice's own number.
            f["invoice_number"] = other
            if kind != "receipt":
                other.confidence = min(other.confidence, 0.6)
        f["po_number"] = find_labelled(outside, LABELS["po_number"], read_id)
    f["issue_date"] = find_labelled(outside, LABELS["issue_date"], date_reader(order),
                                    lambda s, m: bool(re.search(r"\b(?:due|delivery|ship\w*|expir\w*)\b", s.text[:m.end() + 5], re.I)))
    if kind != "purchase_order" and f["issue_date"] and re.match(ORDER_DATE, f["issue_date"].source_text or "", re.I):
        f["issue_date"].confidence = min(f["issue_date"].confidence, 0.6)  # the day it was ordered, not the day it was billed
    if titled := _german_title(outside):
        f["invoice_number"], f["issue_date"] = titled
    f["due_date"] = find_labelled(outside, LABELS["due_date"], date_reader(order))
    f["payment_terms"] = find_labelled(outside, LABELS["payment_terms"], read_terms) or _loose_terms(outside)
    if not f["issue_date"]:
        f["issue_date"] = _loose_date(outside, order, f["due_date"])
    if inferred:
        for name in ("issue_date", "due_date"):
            field = f[name]
            if field and any(unsure for *_, unsure in parse.dates(field.source_text or "")):
                # The order is inferred, not printed. The place the document is from, or terms that fit, support it.
                field.confidence = min(field.confidence, 0.88 if home_currency(text) == f["currency"].value or _terms_fit(f) else 0.8)

    for spec in custom:
        reader = {"date": date_reader(order), "money": _money_reader(mark), "text": read_text}[spec.type]
        f[f"custom:{spec.key}"] = find_labelled(outside, [r"(?<!\w)" + re.escape(a) + r"(?!\w)" for a in spec.aliases], reader)

    result.fields = {k: v for k, v in f.items() if v is not None}
    result.notes += _unread(result, outside, lines, mark, kind)
    for name, label in (("issue_date", "document date"), ("due_date", "due date")):
        field = result.fields.get(name)
        if field and field.confidence <= 0.6 and any(u for *_, u in parse.dates(field.source_text or "")):
            result.notes.append(Note("ambiguous_date", f"The {label} could be read day-first or month-first. "
                                     "Check it against the document.", name))
    return result


def _terms_fit(f: dict[str, Field | None]) -> bool:
    issued, due, terms = f.get("issue_date"), f.get("due_date"), f.get("payment_terms")
    days = term_days(terms.value) if terms else None
    return bool(days and issued and due and date.fromisoformat(due.value or "") - date.fromisoformat(issued.value or "") == timedelta(days=days))


def _anything_with_digits(text: str):
    m = re.match(r"[\s:]*([^\s:]*\d\S*)", text)
    return (m[1], m.start(1), m.end(1), 1.0) if m else None


def _unread(result: Extraction, lines: list[Line], everything: list[Line], mark: str, kind: str) -> list[Note]:
    """What is printed but was not understood. Saying nothing would let the document pass as complete."""
    notes = []
    if "tax" not in result.fields:
        for line in lines:
            m = re.search("|".join(AMOUNTS["tax"]), line.text, re.I)
            if m and not re.search(r"withh|\bincl|excl|\btota|summary|\b(?:id|reg|no)\b", line.text, re.I) and \
                    any(_is_amount(line.text[a:b], False) for _, a, b in parse.money(line.text[m.end():], mark) if a >= 0):
                notes.append(Note("tax_not_read", "The document mentions tax, but the amount could not be read with certainty.", "tax", "warning"))
                break
    if "tax" not in result.fields and not notes and kind != "purchase_order":
        for line in everything:
            rate = re.search(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,4})?)\s?%", line.text)
            included = re.search(r"\bincl\w*\W+(?:\w+\W+){0,2}(?:vat|tax|gst|iva|tva)\b|\b(?:vat|tax|gst|iva|tva)\s+(?:is\s+)?incl|\binkl\w*\W+(?:ust|mwst)|"
                r"\biva\s+inclu", line.text, re.I)
            taxed = rate and Decimal(rate[1].replace(",", ".")) and re.search(r"\b(?:vat|gst|hst|iva|tva|ust|mwst|sales\s+tax)\b", line.text, re.I)
            if included and not re.search(r"\bexcl|\bnot\s+incl", line.text, re.I) or taxed:
                notes.append(Note("tax_not_read", "The document says tax is included or charged, but no amount of tax was read.", "tax", "warning"))
                break
    if total := result.fields.get("total"):
        # A subtotal that already includes the tax is a second statement of the total. It has to agree with it.
        less = Decimal(result.fields["discount"].value) if "discount" in result.fields else Decimal(0)
        more = Decimal(result.fields["shipping"].value) if "shipping" in result.fields else Decimal(0)
        for line in lines:
            if re.search(r"sub\s*-?\s*total", line.text, re.I) and re.search(r"\bincl", line.text, re.I) and \
                    (stated := [v for v, a, b in parse.money(line.text, mark) if _is_amount(line.text[a:b], False)]) and \
                    abs(stated[-1] - less + more - Decimal(total.value)) > Decimal("0.01"):
                notes.append(Note("gross_mismatch", f"The subtotal including tax is {stated[-1]:,.2f}, but the total is "
                                  f"{Decimal(total.value):,.2f}.", "total", "error"))
                break
    if "due_date" not in result.fields and find_labelled(lines, LABELS["due_date"][:4], _anything_with_digits):
        notes.append(Note("due_date_not_read", "A due date is printed, but it could not be read with certainty.", "due_date", "warning"))
    numbers = {n.value for p in sorted({ln.page.number for ln in everything}) if
               (n := find_labelled([ln for ln in everything if ln.page.number == p], LABELS["invoice_number"][:1], read_id, _not_own_number))}
    if len(numbers) > 1:
        notes.append(Note("several_documents", f"This file seems to hold {len(numbers)} documents. Split it and upload them one by one.", None, "error"))
    text = "\n".join(ln.text for ln in lines)
    if kind == "receipt" and "invoice_number" not in result.fields and re.search(r"invoice|\bfac?tura\b", text, re.I):
        notes.append(Note("number_not_read", "This is an invoice, but its number could not be read with certainty.", "invoice_number", "warning"))
    if kind in ("invoice", "credit_note", "purchase_order") and not result.items:
        notes.append(Note("no_line_items", "No line items were read. Add them, or confirm there are none.", None, "warning"))
    return notes


def _titled_number(lines: list[Line]) -> Field | None:
    """ "Invoice    7304117": the word alone in its column, with the number beside it."""
    for line in lines:
        for seg, value in zip(line.segments, line.segments[1:], strict=False):
            if re.fullmatch(r"\W*(?:tax\s+)?invoice\W*", seg.text, re.I) and re.fullmatch(r"(?=(?:\D*\d){4})[A-Z0-9][A-Z0-9/_\-]{3,24}", value.text, re.I) \
                    and not parse.dates(value.text):
                box, ocr = evidence(value.words, value.page)
                return Field(value.text, round(0.9 * ocr, 3), value.page.number, box, f"{seg.text} {value.text}")
    return None


def _series_number(lines: list[Line]) -> Field | None:
    for line in lines:
        for seg in line.segments:
            if m := SERIES_NUMBER.search(seg.text):
                box, ocr = evidence(words_at(seg, m.start(), m.end()), seg.page)
                return Field(m[0], round(0.95 * ocr, 3), seg.page.number, box, seg.text[:200])
    return None


def _not_own_number(seg: Segment, m: re.Match) -> bool:
    return bool(re.search(r"\b(?:original|against|related|ref(?:er|erence)?\s+(?:to|inv\w*)|supplier|certificad\w*|member|table|station|cliente|"
                          r"contrib\w*|gst|postal)\b", seg.text, re.I))


def _money_reader(mark: str) -> Reader:
    def read(text: str):
        found = parse.money(text[:40], mark)
        return (parse.canonical(found[0][0]), found[0][1], found[0][2], 1.0) if found else None
    return read


def read_text(text: str):
    lead = re.match(r"[\s:#\-–.]*", text).end()
    value = text[lead:].strip()
    return (value[:200], lead, lead + len(value[:200]), 0.95) if value else None


GERMAN_TITLE = re.compile(r"^\W*(?:\w+\s+)?\w*(?:rechnung|gutschrift|rechnungskorrektur)\b.{0,30}?\b(?:nr\b\.?|nummer|no\b\.?)\s*:?\s*(\S*\d\S*)\s+vom\s+"
                          r"(\d{1,2}\.\s?\d{1,2}\.\s?\d{4})", re.I)


def _german_title(lines: list[Line]) -> tuple[Field, Field] | None:
    """ "Teilrechnung Hof (412) Nr. 480317 vom 06.06.2025": number and date in one phrase, which may span columns."""
    for line in lines:
        m = GERMAN_TITLE.match(line.text)
        if not m or not (day := parse.dates(m[2], "dmy")):
            continue
        out = []
        for value, printed in ((m[1], m[1]), (day[0][0].isoformat(), m[2])):
            words = [w for w in line.words if w.text and w.text in printed]
            if not words:
                return None
            box, ocr = evidence(words, line.page)
            out.append(Field(value, round(0.95 * ocr, 3), line.page.number, box, line.text[:200]))
        return out[0], out[1]
    return None


def _loose_terms(lines: list[Line]) -> Field | None:
    for line in lines:
        for seg in line.segments:
            if m := re.search(r"\bnet\s*\d{1,3}(?:\s*days)?\b|\bdue\s+(?:up)?on\s+receipt\b", seg.text, re.I):
                box, ocr = evidence(words_at(seg, m.start(), m.end()), seg.page)
                return Field(" ".join(m[0].split()), round(0.9 * ocr, 3), seg.page.number, box, seg.text[:200])
    return None


def _loose_date(lines: list[Line], order: str | None, due: Field | None) -> Field | None:
    """An unlabelled date near the top is probably the document date: offered, but at low confidence."""
    first = lines[0].page.number if lines else 0
    different = {v for ln in lines if ln.page.number == first for s in ln.segments for v, *_ in parse.dates(s.text, order)
                 if not (due and v.isoformat() == due.value)}
    for line in lines:
        if line.page.number != first:
            break
        for seg in line.segments:
            for value, a, b, unsure in parse.dates(seg.text, order):
                if due and value.isoformat() == due.value or re.search(r"\b(?:due|deliver|ship|expir)", seg.text, re.I):
                    continue
                box, ocr = evidence(words_at(seg, a, b), seg.page)
                alone = len(seg.text) - (b - a) < 12 and len(different) == 1  # with several dates, position proves nothing
                return Field(value.isoformat(), round((0.6 if unsure else 0.88 if alone else 0.75) * ocr, 3),
                             seg.page.number, box, seg.text[:200])
    return None
