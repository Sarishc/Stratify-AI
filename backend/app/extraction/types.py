"""Shared shapes for the extraction pipeline."""
from dataclasses import dataclass, field


class UnreadableDocument(Exception):
    """The file cannot be processed. `message` is safe to show the customer."""

    def __init__(self, code: str, message: str):
        super().__init__(code, message)  # both, so it survives being sent between processes
        self.code, self.message = code, message


@dataclass(slots=True)
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    conf: float = 1.0  # OCR certainty; 1.0 for text embedded in the file

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def height(self) -> float:
        return self.y1 - self.y0


@dataclass
class Page:
    number: int
    width: float
    height: float
    words: list[Word]
    ocr: bool = False
    skew: float = 0.0  # vertical drift per unit of x, removed when grouping words into lines


@dataclass
class Segment:
    """Words that sit together on a line: one table cell, label or phrase."""
    words: list[Word]
    page: Page

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def x0(self) -> float:
        return self.words[0].x0

    @property
    def x1(self) -> float:
        return max(w.x1 for w in self.words)

    @property
    def y0(self) -> float:
        return min(w.y0 for w in self.words)

    @property
    def y1(self) -> float:
        return max(w.y1 for w in self.words)

    @property
    def height(self) -> float:
        return sorted(w.height for w in self.words)[len(self.words) // 2]


@dataclass
class Line:
    segments: list[Segment]
    page: Page

    @property
    def text(self) -> str:
        return "  ".join(s.text for s in self.segments)

    @property
    def words(self) -> list[Word]:
        return [w for s in self.segments for w in s.words]

    @property
    def y0(self) -> float:
        return min(s.y0 for s in self.segments)

    @property
    def y1(self) -> float:
        return max(s.y1 for s in self.segments)


@dataclass
class Field:
    value: str | None                    # canonical: ISO date, plain decimal, or text
    confidence: float
    page: int | None = None
    bbox: list[float] | None = None      # fractions of the page
    source_text: str | None = None


@dataclass
class Item:
    description: str | None = None
    quantity: str | None = None
    unit_price: str | None = None
    amount: str | None = None
    page: int | None = None


@dataclass
class Note:
    """Something the engine noticed that a person should check."""
    code: str
    message: str
    field: str | None = None
    severity: str = "warning"


@dataclass
class Extraction:
    doc_type: str
    fields: dict[str, Field] = field(default_factory=dict)
    items: list[Item] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    extractor: str = "rules-2"
    cost_usd: float = 0.0
    checks: list[Note] = field(default_factory=list)  # business-rule findings
    page_count: int = 1
    text_method: str = "text"


@dataclass(frozen=True)
class CustomSpec:
    """A field an organization defined for itself."""
    key: str
    label: str
    aliases: tuple[str, ...]
    type: str  # text | date | money
