"""Parsing of money, dates and currencies. Ambiguity is reported, never guessed away silently."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

SYMBOLS = {"€": "EUR", "£": "GBP", "₹": "INR", "¥": "JPY", "US$": "USD", "C$": "CAD", "CA$": "CAD", "A$": "AUD",
           "AU$": "AUD", "NZ$": "NZD", "S$": "SGD", "HK$": "HKD", "R$": "BRL", "N$": "NAD", "zł": "PLN", "₱": "PHP",
           "₩": "KRW", "₺": "TRY", "₦": "NGN", "฿": "THB", "₫": "VND", "₪": "ILS", "Kč": "CZK", "RM": "MYR", "Rp": "IDR",
           "R": "ZAR"}
CODES = ("USD EUR GBP CAD AUD NZD INR JPY CHF SEK NOK DKK SGD HKD ZAR AED SAR BRL MXN PLN CZK HUF CNY KRW THB "
         "IDR MYR PHP TRY ILS NAD BWP ZMW KES NGN GHS TZS UGX EGP PKR LKR BDT VND TWD RON BGN ISK RSD UAH QAR KWD").split()
CODE_RE = re.compile(r"\b(" + "|".join(CODES) + r")\b")
# Letters count as a currency only when a number follows: "R 37 501,09", "RM8.20", "K 1,250.00".
_LETTERS = r"(?:RM|Rp\.?|R|K|E)(?=\s?\d)"
_SIGN = r"(?:US|CA|C|AU|A|NZ|S|HK|R|N)?\$|[€£₹¥₱₩₺₦฿₫₪]|zł|Kč"
SYMBOL_RE = re.compile(_SIGN + r"|(?<![\w.,/-])(?:RM|Rp|R)(?=\.?\s?\d[\d ,.]*[.,]\d{2,3}\b)")

_NUM = r"\d{1,3}(?:[,.' \u00a0\u202f]\d{3})+(?:[.,]\d{1,4})?|\d+[.,] \d{2}(?![\d.,])|\d+(?:[.,]\d{1,4})?"
MONEY_RE = re.compile(
    r"(?<![\w.,/§-])(?P<open>\()?\s?(?P<neg>[-−–])?\s?(?:" + _SIGN + "|" + _LETTERS + r"|(?:" + "|".join(CODES) +
    r")\b)?\s?(?P<neg2>[-−–])?(?P<num>" + _NUM + r")(?P<neg3>-)?(?P<close>\))?(?![\w%/]|[.,]\d|-\d|\s?%)")

MONTHS = {m: i for i, names in enumerate((
    ("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",), ("jun", "june"),
    ("jul", "july"), ("aug", "august"), ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"),
    ("dec", "december")), 1) for m in names}
for _names in ("janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro",
               "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
               "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
               "januar februar märz april mai juni juli august september oktober november dezember",
               "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre"):
    MONTHS |= {name: i for i, name in enumerate(_names.split(), 1)}
MONTHS["0ct"] = 10  # the commonest misreading on scans
_MON = "(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"
DATE_RES = (
    ("ymd", re.compile(r"\b((?:19|20)\d\d)[-/.](\d{1,2})[-/.](\d{1,2}?|\d\d)(?=\d\d:\d\d|\D|$)")),
    ("dmony", re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s\-/.]*(?:(?:of|de|del)\s+)?" + _MON + r"(?:\s+(?:de|del))?[\s\-/.,]*((?:19|20)\d\d|\d\d)\b", re.I)),
    ("mondy", re.compile(r"\b" + _MON + r"\s*(\d{1,2})(?:st|nd|rd|th)?[\s,.]+((?:19|20)\d\d)\b", re.I)),
    ("num", re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.]((?:19|20)\d\d(?=\d\d:|\D|$)|\d\d\b)")),
)


def decimal_mark(text: str) -> str:
    """The document's decimal separator, or "" where it has none, decided from every number that is unambiguous."""
    comma = len(re.findall(r"\d,\d{2}(?![\d,.])", text)) + 2 * len(re.findall(r"\d\.\d{3},\d{2}\b", text))
    dot = len(re.findall(r"\d\.\d{2}(?![\d,.])", text)) + 2 * len(re.findall(r"\d,\d{3}\.\d{2}\b", text))
    if comma == dot == 0 and re.search(r"(?<!\d)(?<!\d[.,])[1-9]\d{0,2}[.,]\d{3}(?![\d.,])", text):
        return ""  # nothing is printed with cents, so 45.500 and 45,500 are both grouped in thousands
    return "," if comma > dot else "."


def number(raw: str, mark: str = ".") -> Decimal | None:
    raw = re.sub(r"[\s\u00a0\u202f']", "", raw)
    seps = [c for c in raw if c in ".,"]
    if len(set(seps)) == 2:
        mark = max(".,", key=raw.rfind)  # with both present, the last one is the decimal
    elif seps and (len(seps) > 1 or len(raw) - raw.index(seps[0]) - 1 != 3):
        # Repeated, it groups thousands. Once and not followed by three digits, it is the decimal.
        mark = {",": ".", ".": ","}[seps[0]] if len(seps) > 1 else seps[0]
    if not mark and raw.startswith("0"):
        mark = seps[0] if seps else "."
    if not mark:
        raw = raw.replace(",", "").replace(".", "")
    raw = raw.replace("," if mark == "." else ".", "").replace(mark or ".", ".")
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


def money(text: str, mark: str = ".") -> list[tuple[Decimal, int, int]]:
    """Every amount in the text as (value, start, end)."""
    found = []
    for m in MONEY_RE.finditer(text):
        value = number(m["num"], mark)
        if value is None:
            continue
        negative = m["neg"] or m["neg2"] or m["neg3"] or (m["open"] and m["close"])
        found.append((-value if negative else value, m.start(), m.end()))
    return found


def canonical(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        whole, frac = text.split(".")
        frac = frac.rstrip("0")
        return f"{whole}.{frac.ljust(2, '0')}"
    return f"{text}.00"


def _date(y: int, m: int, d: int) -> date | None:
    if y < 100:
        y += 2000
    try:
        return date(y, m, d)
    except ValueError:
        return None


def dates(text: str, order: str | None = None) -> list[tuple[date, int, int, bool]]:
    """Every date as (value, start, end, ambiguous). `order` is dmy, mdy or None when unknown."""
    found: list[tuple[date, int, int, bool]] = []
    for kind, rx in DATE_RES:
        for m in rx.finditer(text):
            if any(m.start() < e and s < m.end() for _, s, e, _ in found):
                continue
            unsure = False
            if kind == "ymd":
                value = _date(int(m[1]), int(m[2]), int(m[3]))
            elif kind == "dmony":
                value = _date(int(m[3]), MONTHS[m[2].lower()], int(m[1]))
            elif kind == "mondy":
                value = _date(int(m[3]), MONTHS[m[1].lower()], int(m[2]))
            else:
                a, b, y = int(m[1]), int(m[2]), int(m[3])
                if a > 12:
                    value = _date(y, b, a)
                elif b > 12:
                    value = _date(y, a, b)
                else:
                    if order is None and "." in m[0]:
                        order = "dmy"  # dotted dates are written day first everywhere they are used
                    unsure = order is None and a != b
                    value = _date(y, b, a) if order == "dmy" else _date(y, a, b)
                if y < 100 and "-" in m[0] and 15 <= a <= 31 and b <= 12 and y <= 31:
                    unsure = True  # 17-11-24 may start with the day or with the year
            if value and 1990 <= value.year <= 2100:
                found.append((value, m.start(), m.end(), unsure))
    return sorted(found, key=lambda f: f[1])


def date_order(text: str) -> str | None:
    """Day-first or month-first, if any date in the document settles it."""
    votes = set()
    for m in DATE_RES[3][1].finditer(text):
        a, b = int(m[1]), int(m[2])
        if a > 12 >= b:
            votes.add("dmy")
        elif b > 12 >= a:
            votes.add("mdy")
    return votes.pop() if len(votes) == 1 else None
