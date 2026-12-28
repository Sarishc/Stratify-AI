"""Plain-English questions, answered by a closed set of queries.

A small grammar turns the question into a typed Request; SQLAlchemy builds the SQL. No text from
the question, and no model output, is ever executed. Words that are not understood are reported.
"""
import calendar
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.extraction import parse
from app.extraction.validate import DOC_TYPES
from app.models import Document, ValidationIssue, Vendor

LIMIT = 50
EXAMPLES = ["Which vendors sent the most invoices this month?", "What invoices are awaiting approval?",
            "What is the total of approved invoices last month?", "Which invoices have inconsistent totals?"]
STATUS_TEXT = {"approved": "approved", "rejected": "rejected", "failed": "failed", "review": "awaiting approval",
               "any": "in any status"}


@dataclass
class Request:
    measure: str = "list"           # list | count | sum | average
    group: str | None = None        # vendor | month | currency
    rank_by: str = "count"
    status: str | None = None       # approved | review | rejected | failed | any
    doc_type: str | None = None
    issues: tuple[str, ...] = ()
    vendor: Vendor | None = None
    currency: str | None = None
    start: date | None = None
    end: date | None = None
    overdue: bool = False
    over: str | None = None
    under: str | None = None
    unknown: list[str] = field(default_factory=list)


TYPES = (("purchase_order", r"purchase\s+orders?|\bpos?\b"), ("credit_note", r"credit\s+(?:notes?|memos?)"),
         ("receipt", r"receipts?"), ("invoice", r"invoices?|bills?"))
ISSUES = ((("total_mismatch", "line_items_mismatch", "line_math"),
           r"(?:in(?:consistent|correct)|wrong|mismatch\w*|bad)\s*(?:totals?|amounts?|math|arithmetic|sums?)?|(?:totals?|amounts?)\s+(?:that\s+)?"
           r"(?:do(?:es)?\s*(?:not|n't)|don't|doesn't)\s+(?:add\s+up|match|reconcile)|don't\s+add\s+up"),
          (("duplicate",), r"(?:possible\s+)?duplicates?|duplicated"), (("missing_field",), r"missing\s+(?:fields?|information|data|values?)|incomplete"))
FILLER = set("""a about actual all am an and any approximately are as at be been by can could currently did do does document documents docs each
 entire ever find for from get give had has have how i in is it list many me more much my need of on one only or our out please records record
 sent send show so some still tell than that the their them there these they this to up us was we were what whats what's when which who whose
 will with you value amount amounts total totals sum spend spent spending paid pay cost costs dollar dollars number count issued issue received
 receive most highest biggest largest top least lowest per every containing contain contains worth between since until before after through
 date range dated month year vendor vendors supplier suppliers currency currencies average mean status""".split())


def understand(question: str, vendors: list[Vendor], today: date) -> Request:
    r, rest = Request(), " " + re.sub(r"[?!]", " ", question.lower()).replace("’", "'") + " "

    def take(pattern: str) -> re.Match | None:
        nonlocal rest
        m = re.search(pattern, rest)
        if m:
            rest = rest[:m.start()] + " " + rest[m.end():]
        return m

    for v in sorted(vendors, key=lambda v: -len(v.name)):
        names = {v.name.lower(), v.normalized_name}
        if any(len(n) > 2 and take(rf"(?<!\w){re.escape(n)}(?!\w)") for n in names):
            r.vendor = v
            break
    _dates(r, take, today)
    for codes, rx in ISSUES:
        if take(rx):
            r.issues, r.status = codes, r.status or "any"
            break
    if take(r"\boverdue\b|past\s+due"):
        r.overdue, r.status = True, "approved"
    if take(r"(?:awaiting|waiting\s+for|pending|need(?:s|ing)?|to|for|in)\s+(?:my\s+|our\s+)?(?:approval|review)|\bunapproved\b|not\s+(?:yet\s+)?approved|"
            r"\bpending\b|to\s+(?:be\s+)?(?:approved?|reviewed?)|open\s+for\s+review"):
        r.status = "review"
    elif take(r"\brejected\b"):
        r.status = "rejected"
    elif take(r"\bfailed\b"):
        r.status = "failed"
    elif take(r"\bapproved\b"):
        r.status = "approved"
    for kind, rx in TYPES:
        if take(rf"\b(?:{rx})\b"):
            r.doc_type = kind
            break
    if m := take(r"(?:over|above|more\s+than|greater\s+than|at\s+least|exceeding)\s+[$€£]?\s?(\d[\d,]*(?:\.\d+)?)(k\b)?"):
        r.over = str(float(m[1].replace(",", "")) * 1000) if m[2] else m[1].replace(",", "")
    if m := take(r"(?:under|below|less\s+than)\s+[$€£]?\s?(\d[\d,]*(?:\.\d+)?)(k\b)?"):
        r.under = str(float(m[1].replace(",", "")) * 1000) if m[2] else m[1].replace(",", "")
    if m := take(r"\b(" + "|".join(c.lower() for c in parse.CODES if c not in ("ALL", "TRY")) + r")\b"):
        r.currency = m[1].upper()

    q = question.lower()
    if re.search(r"\b(?:which|what|who|top|by|per|each)\b.{0,20}\b(?:vendors?|suppliers?)\b|\b(?:vendors?|suppliers?)\s+(?:with|sent|issued|by)\b", q) and not r.vendor:
        r.group = "vendor"
    elif re.search(r"\b(?:by|per|each|every)\s+month\b|\bmonthly\b", q):
        r.group = "month"
        take(r"\bmonthly\b")
    money = re.search(r"\b(?:spen[dt]|spending|cost|paid|worth|value|amounts?|sum)\b|\btotals?\s+(?:of|for|invoice|amount|spend|value)|\bhow\s+much\b|"
                      r"\b(?:highest|biggest|largest)\b", q) and not r.issues
    if re.search(r"\baverage\b|\bmean\b", q):
        r.measure = "average"
    elif re.search(r"\bhow\s+many\b|\bnumber\s+of\b|\bcount\b", q):
        r.measure = "count"
    elif money and not re.search(r"^\s*(?:which|list|show)\b.*\binvoices?\b", q) or money and r.group:
        r.measure = "sum"
    elif r.group:
        r.measure = "count"
    r.rank_by = "sum" if r.measure == "sum" else "count"
    r.status = r.status or "approved"
    r.unknown = [w for w in re.findall(r"[a-z0-9'&.-]*[a-z0-9]", rest) if w not in FILLER]
    return r


def _month(y: int, m: int) -> tuple[date, date]:
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def _dates(r: Request, take, today: date) -> None:
    month = "|".join(sorted(parse.MONTHS, key=len, reverse=True))
    iso = r"(\d{4}-\d\d-\d\d)"

    def day(value: str) -> date | None:
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None

    if m := take(rf"\b(?:between|from)\s+{iso}\s+(?:and|to|until|through)\s+{iso}"):
        r.start, r.end = day(m[1]), day(m[2])
    elif m := take(rf"\b(?:since|after|from)\s+{iso}"):
        r.start = day(m[1])
    elif m := take(rf"\b(?:before|until|up\s+to)\s+{iso}"):
        r.end = day(m[1])
    elif m := take(r"\b(?:in\s+the\s+)?(?:last|past)\s+(\d{1,3})\s+(day|week|month)s?\b"):
        r.start, r.end = today - timedelta(days=int(m[1]) * {"day": 1, "week": 7, "month": 30}[m[2]]), today
    elif take(r"\bthis\s+month\b"):
        r.start, r.end = _month(today.year, today.month)
    elif take(r"\blast\s+month\b"):
        prev = today.replace(day=1) - timedelta(days=1)
        r.start, r.end = _month(prev.year, prev.month)
    elif take(r"\bthis\s+year\b|\byear\s+to\s+date\b|\bytd\b"):
        r.start, r.end = date(today.year, 1, 1), date(today.year, 12, 31)
    elif take(r"\blast\s+year\b"):
        r.start, r.end = date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)
    elif take(r"\bthis\s+week\b"):
        r.start = today - timedelta(days=today.weekday())
        r.end = r.start + timedelta(days=6)
    elif (m := take(r"\bq([1-4])\s*(20\d\d)?\b")) or (m := take(r"\b(this|last)\s+quarter\b")):
        if m[1] in "1234":
            y, n = int(m[2] or today.year), int(m[1])
        else:
            y, n = today.year, (today.month - 1) // 3 + 1
            if m[1] == "last":
                y, n = (y, n - 1) if n > 1 else (y - 1, 4)
        r.start, r.end = date(y, n * 3 - 2, 1), _month(y, n * 3)[1]
    elif (m := take(rf"\b(?:in|for|during|of)\s+({month})\b\.?\s*(20\d\d)?")) or (m := take(rf"\b({month})\s+(20\d\d)\b")):
        n = parse.MONTHS[m[1]]
        # A month without a year is the most recent one.
        r.start, r.end = _month(int(m[2]) if m[2] else today.year - (n > today.month), n)
    elif m := take(r"\b(?:in|for|during)\s+(20\d\d)\b"):
        r.start, r.end = date(int(m[1]), 1, 1), date(int(m[1]), 12, 31)


def describe(r: Request) -> str:
    noun = DOC_TYPES[r.doc_type].lower() + "s" if r.doc_type else "documents"
    lead = {"list": "List of", "count": "Number of", "sum": "Total value of", "average": "Average value of"}[r.measure]
    out = f"{lead} {noun} {STATUS_TEXT[r.status]}"
    if r.issues:
        out += {"duplicate": ", flagged as possible duplicates", "missing_field": ", with missing details"}.get(r.issues[0], ", whose amounts do not add up")
    if r.overdue:
        out += ", with a due date before today"
    if r.vendor:
        out += f", from {r.vendor.name}"
    if r.currency:
        out += f", in {r.currency}"
    if r.over:
        out += f", over {float(r.over):,.2f}"
    if r.under:
        out += f", under {float(r.under):,.2f}"
    if r.start or r.end:
        out += f", dated {f'{r.start:%d %b %Y} to {r.end:%d %b %Y}' if r.start and r.end else f'from {r.start:%d %b %Y}' if r.start else f'up to {r.end:%d %b %Y}'}"
    return out + ({"vendor": ", by vendor", "month": ", by month"}.get(r.group, "")) + "."


def answer(db: Session, org_id: uuid.UUID, question: str, today: date | None = None) -> dict:
    today = today or date.today()
    db.rollback()
    db.execute(text("SET TRANSACTION READ ONLY"))  # enforced by PostgreSQL, not by convention
    db.execute(text("SET LOCAL statement_timeout = '5s'"))
    r = understand(question, list(db.scalars(select(Vendor).where(Vendor.org_id == org_id).limit(5000))), today)
    base = {"columns": [], "rows": [], "source_filters": {}, "suggestions": EXAMPLES}
    if r.unknown:
        return base | {"understood": False, "kind": "none", "interpretation":
                       "I did not understand: " + ", ".join(f"“{w}”" for w in dict.fromkeys(r.unknown)) + ". No answer is better than a wrong one. "
                       "Try a vendor name exactly as it appears in Vendors, or one of these."}

    where = [Document.org_id == org_id]
    statuses = {"review": ("needs_review", "ready"), "any": None}.get(r.status, (r.status,))
    if statuses:
        where.append(Document.status.in_(statuses))
    if r.doc_type:
        where.append(Document.doc_type == r.doc_type)
    if r.vendor:
        where.append(Document.vendor_id == r.vendor.id if r.status == "approved" else func.lower(Document.vendor_name) == r.vendor.name.lower())
    if r.currency:
        where.append(Document.currency == r.currency)
    if r.start:
        where.append(Document.issue_date >= r.start)
    if r.end:
        where.append(Document.issue_date <= r.end)
    if r.overdue:
        where.append(Document.due_date < today)
    if r.over:
        where.append(Document.total > r.over)
    if r.under:
        where.append(Document.total < r.under)
    if r.issues:
        where.append(Document.id.in_(select(ValidationIssue.document_id).where(ValidationIssue.org_id == org_id, ValidationIssue.code.in_(r.issues))))

    filters = {k: v for k, v in {"status": ",".join(statuses) if statuses else None, "doc_type": r.doc_type, "currency": r.currency,
                                 "date_from": r.start and r.start.isoformat(), "date_to": r.end and r.end.isoformat(),
                                 "issue": r.issues[0] if len(r.issues) == 1 else None, "q": r.vendor and r.vendor.name}.items() if v}
    out = base | {"understood": True, "interpretation": describe(r), "source_filters": filters, "suggestions": []}
    n, total = func.count(), func.sum(Document.total)
    value = func.avg(Document.total) if r.measure == "average" else total

    if r.measure == "list":
        docs = db.scalars(select(Document).where(*where).order_by(Document.issue_date.desc().nulls_last(), Document.id).limit(LIMIT + 1)).all()
        return out | {"kind": "table", "columns": ["Vendor", "Number", "Date", "Due", "Total", "id"], "truncated": len(docs) > LIMIT, "rows": [
            [d.vendor_name, d.invoice_number, d.issue_date and d.issue_date.isoformat(), d.due_date and d.due_date.isoformat(),
             _money(d.total, d.currency), str(d.id)] for d in docs[:LIMIT]]}
    if r.group is None:
        if r.measure == "count":
            return out | {"kind": "number", "columns": ["Documents"], "rows": [[str(db.scalar(select(n).where(*where)))]]}
        rows = db.execute(select(Document.currency, value, n).where(*where, Document.total.is_not(None)).group_by(Document.currency).order_by(n.desc())).all()
        return out | {"kind": "number", "columns": ["Average" if r.measure == "average" else "Total", "Documents"],
                      "rows": [[_money(v, c), str(k)] for c, v, k in rows] or [["No matching documents", "0"]]}

    key = func.to_char(Document.issue_date, "YYYY-MM") if r.group == "month" else Document.vendor_name
    if r.measure == "count":
        query = select(key, n).where(*where, key.is_not(None)).group_by(key).order_by(key.desc() if r.group == "month" else n.desc(), key).limit(LIMIT + 1)
        rows = [[k, str(c)] for k, c in db.execute(query)]
        columns = [r.group.capitalize(), "Documents"]
    else:  # amounts in different currencies are never added together
        query = select(key, Document.currency, value, n).where(*where, key.is_not(None), Document.total.is_not(None)).group_by(key, Document.currency)
        query = query.order_by(key.desc() if r.group == "month" else value.desc(), key).limit(LIMIT + 1)
        rows = [[k, _money(v, c), str(m)] for k, c, v, m in db.execute(query)]
        columns = [r.group.capitalize(), "Average" if r.measure == "average" else "Total", "Documents"]
    return out | {"kind": "table", "columns": columns, "rows": rows[:LIMIT], "truncated": len(rows) > LIMIT}


def _money(value, currency: str | None) -> str | None:
    return None if value is None else f"{value:,.2f} {currency or '(no currency)'}"
