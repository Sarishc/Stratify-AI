"""Measure extraction on documents made by other people.

python -m evals.external fetch                         download the sets (about 1.4 GB) into data/corpora, which Git ignores
python -m evals.external run --split dev --errors      while improving the engine
python -m evals.external run --split heldout           for the published figures; it never shows single documents

A set is split by supplier or by original document, never by picture, so nothing in `heldout` has a near copy in `dev`.
Sources, licenses and what each set can and cannot tell: docs/market-readiness/EVALUATION.md
"""
# A script for developers: it downloads fixed public addresses and reads back its own cache.
# ruff: noqa: S301, S310, S603, S607, DTZ007, PLC0415
import argparse
import csv
import hashlib
import io
import json
import pickle
import re
import subprocess
import sys
import time
import unicodedata
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "data" / "corpora"
HF = "https://huggingface.co/datasets/{}/resolve/{}/{}"
ZENODO = "https://zenodo.org/api/records/{}/files/{}/content"
FILES = {
    "sroie/test.parquet": HF.format("jsdnrs/ICDAR2019-SROIE", "main", "data/test-00000-of-00001.parquet"),
    "sroie/train.parquet": HF.format("jsdnrs/ICDAR2019-SROIE", "main", "data/train-00000-of-00001.parquet"),
    "cord/test.parquet": HF.format("naver-clova-ix/cord-v2", "main", "data/test-00000-of-00001-9c204eb3f4e11791.parquet"),
    "cord/validation.parquet": HF.format("naver-clova-ix/cord-v2", "main", "data/validation-00000-of-00001-cc3c5779fe22e8ca.parquet"),
    "sparrow/test.parquet": HF.format("katanaml-org/invoices-donut-data-v1", "main", "data/test-00000-of-00001-56af6bd5ff7eb34d.parquet"),
    "sparrow/validation.parquet": HF.format("katanaml-org/invoices-donut-data-v1", "main", "data/validation-00000-of-00001-b8a5c4a6237baf25.parquet"),
    "pt_personal/images.zip": ZENODO.format(7213544, "1_Images.zip"), "pt_personal/ann.zip": ZENODO.format(7213544, "2_Annotations_Json.zip"),
    "pt_company/images.zip": ZENODO.format(6371710, "1_Images.zip"), "pt_company/ann.zip": ZENODO.format(6371710, "2_Annotations_Json.zip"),
}
REPOS = {"ipp": "drew-ipp/invoice-extraction-benchmark", "ib": "jngb-labs/InvoiceBenchmark", "northwind": "AyoubChLin/northwind_PurchaseOrders"}
ARCHIVES = {  # name -> address of a fixed version, folder inside it
    "zugferd": ("https://codeload.github.com/ZUGFeRD/corpus/zip/031269e9c4f15dc1ce79da7e4b3f7dd5d294f059", ""),
    "mustang": ("https://codeload.github.com/ZUGFeRD/mustangproject/zip/f4732d202924158d6fbc2609c3becbb33132aa11", "library/src/test/resources/ZF2"),
    "i2d": ("https://codeload.github.com/invoice-x/invoice2data/zip/5ba78cc53c07671515024cb0babdeb0b64a6a9a5", "tests/compare/"),
}
PICKED = {  # name -> data set, version, file with the answers. Its documents are fetched one by one, chosen by hash.
    "grd": ("GenerateRealData/scanned-invoices-ocr", "c22e64098c212da348ce4ac017bdf7397a53d34f", "annotations/answers.jsonl"),
    "dasta": ("Dasta-GmbH/e-invoice-consistency-100", "f4e1e471dbef0b2e61d801446e60133c6fd3d351", "cases.jsonl"),
    "traps": ("lazz3737/invoice-crash-bench-free-18", "3e3d2f8efe044de3f8aa1d0aebb28442e549a940", "ground_truth.jsonl"),
}
MONEY = ("subtotal", "tax", "total", "discount", "shipping")


@dataclass
class Case:
    corpus: str
    name: str
    group: str                       # what must not be on both sides of the split
    load: tuple                      # where the bytes are; read in the worker process
    truth: dict = field(default_factory=dict)  # only the fields this set has answers for; None means "not printed"
    lines: list | None = None        # line amounts
    kind: tuple = ("invoice",)       # acceptable types
    flag: bool = False               # the document contradicts itself and must not pass
    also: dict = field(default_factory=dict)  # other acceptable answers

    @property
    def split(self) -> str:
        if self.corpus == "broadcast":
            return self.group
        if self.corpus in ("i2d", "mustang", "grd", "grdscan", "dasta", "traps"):  # only ever used as a test
            return "heldout"
        if self.corpus in ("sroie", "cord", "sparrow"):  # published with a test part
            return "heldout" if "test" in self.load[1] else "dev"
        return "heldout" if hashlib.sha256(f"{self.corpus}:{self.group}".encode()).digest()[0] % 2 else "dev"


def number(text) -> str | None:
    """A printed amount, whichever way it separates thousands and cents."""
    s = re.sub(r"[^\d.,\-]", "", str(text or "")).strip(".,")
    if not re.search(r"\d", s):
        return None
    m = re.fullmatch(r"(-?[\d.,]*?)[.,](\d{2})", s)
    try:
        return str(Decimal(f"{re.sub('[.,]', '', m[1]) or 0}.{m[2]}" if m else re.sub("[.,]", "", s)).normalize())
    except InvalidOperation:
        return None


def iso(text: str, *formats: str) -> str | None:
    for f in formats:
        try:
            return datetime.strptime(text.strip(), f).date().isoformat()
        except ValueError:
            continue
    return None


def _parquet(corpus: str):
    import pyarrow.parquet as pq
    for path in sorted((ROOT / corpus).glob("*.parquet")):
        f, at = pq.ParquetFile(path), 0
        columns = [c for c in f.schema_arrow.names if c in ("key", "entities", "ground_truth")]
        for batch in f.iter_batches(columns=columns, batch_size=500):
            for row in batch.to_pylist():
                yield str(path), at, row
                at += 1


def sroie():
    for path, i, r in _parquet("sroie"):
        e = r["entities"]
        when = iso(e["date"], "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y", "%d.%m.%Y", "%Y-%m-%d", "%d %b %Y", "%d-%b-%Y", "%d-%b-%y", "%d %b %y", "%d %B %Y",
                   "%d%m%Y", "%d.%m.%y", "%Y/%m/%d", "%b %d,%Y", "%d/%b/%Y", "%d %b. %Y", "%Y%m%d", "%d-%B-%Y", "%b %d, %Y")
        truth = {"vendor_name": e["company"], "total": number(e["total"])} | ({"issue_date": when} if when else {})
        yield Case("sroie", r["key"], r["key"], ("parquet", path, i), truth, kind=("receipt", "invoice"))


def cord():
    for path, i, r in _parquet("cord"):
        g = json.loads(r["ground_truth"])["gt_parse"]
        total = g.get("total")
        total = total[0] if isinstance(total, list) else total or {}
        price = total.get("total_price") if isinstance(total, dict) else None
        if isinstance(price, str) and number(price):
            yield Case("cord", f"{Path(path).stem[:4]}-{i}", str(i), ("parquet", path, i), {"total": number(price)}, kind=("receipt", "invoice"))


def sparrow():
    for path, i, r in _parquet("sparrow"):
        g = json.loads(r["ground_truth"])["gt_parse"]
        h, s, items = g.get("header") or {}, g.get("summary") or {}, [x for x in g.get("items") or [] if isinstance(x, dict)]
        # The seller is printed with its address, and only together in the answers.
        truth = {"vendor_name": h.get("seller"), "invoice_number": h.get("invoice_no"), "issue_date": iso(h.get("invoice_date") or "", "%m/%d/%Y"),
                 "subtotal": number(s.get("total_net_worth")), "tax": number(s.get("total_vat")), "total": number(s.get("total_gross_worth"))}
        net, gross = ([number(x.get(k)) for x in items] for k in ("item_net_worth", "item_gross_worth"))
        yield Case("sparrow", f"{Path(path).stem[:4]}-{i}", str(i), ("parquet", path, i), {k: v for k, v in truth.items() if v}, net if all(net) else None,
                   also={"lines": gross})


def portuguese():
    for part in ("pt_company", "pt_personal"):
        images, notes = ROOT / part / "images.zip", zipfile.ZipFile(ROOT / part / "ann.zip")
        have = {Path(n).stem: n for n in zipfile.ZipFile(images).namelist() if n.lower().endswith((".jpg", ".jpeg", ".png"))}
        for n in sorted(notes.namelist()):
            if not n.endswith(".txt") or Path(n).stem not in have:
                continue
            try:
                a = json.loads(notes.read(n).decode("utf-8", "replace"))
            except json.JSONDecodeError:
                continue
            truth = {"vendor_name": a.get("company"), "invoice_number": a.get("invoice_number"), "issue_date": iso((a.get("date") or "").replace("/", "-"), "%Y-%m-%d"),
                     "total": number(a.get("total")), "tax": number(a.get("iva_amount"))}
            yield Case("portuguese", f"{part}/{Path(n).stem}", a.get("nif_seller") or n, ("zip", str(images), have[Path(n).stem]),
                       {k: v for k, v in truth.items() if v}, kind=("receipt", "invoice"))


def ipp():
    base = ROOT / "ipp" / "corpus" / "v1"
    for d in json.loads((base / "manifest.json").read_text())["documents"]:
        e = d["expected"]
        names = {"invoice_date": "issue_date"}
        truth = {names.get(k, k): e.get(k) for k in e["scored"] if k in ("vendor_name", "invoice_number", "invoice_date", "due_date", "currency", *MONEY)}
        truth = {k: (str(Decimal(str(abs(v))).normalize()) if k in MONEY and v is not None else v) for k, v in truth.items()}
        lines = [str(Decimal(str(abs(x["amount"]))).normalize()) for x in e["lines"]] if "line_items" in e["scored"] else None
        kind = {"credit_note": ("credit_note",), "statement": ("other", "bank_statement", "financial_report")}.get(d["kind"], ("invoice",))
        yield Case("ipp", d["doc_id"], d["base_id"] or d["doc_id"], ("file", str(base / d["file"])), truth, lines, kind, e["should_flag"] or d["kind"] == "multi_invoice")


def ib():
    for p in sorted((ROOT / "ib" / "output" / "ground_truth").glob("*.json")):
        d = json.loads(p.read_text())
        pdf = next((ROOT / "ib" / "output" / "pdf").glob(f"{p.stem}*.pdf"), None)
        if pdf is None:
            continue
        m = lambda v: str(abs(Decimal(v)).normalize()) if v else None  # noqa: E731
        truth = {"vendor_name": d["vendor"], "invoice_number": d["invoice_id"], "issue_date": d["date"], "due_date": d["due_date"], "currency": d["currency"],
                 "total": m(d["rendered_total"]), "subtotal": m(d["rendered_subtotal"])}
        yield Case("ib", p.stem, d["vendor"], ("file", str(pdf)), truth, [m(x["amount"]) for x in d["line_items"]],
                   ("credit_note",) if d["is_credit_note"] else ("invoice",), d["variants"]["consistency"] != "correct")


def northwind():
    for p in sorted((ROOT / "northwind").glob("*.pdf"))[:60]:
        n = re.search(r"\d+", p.stem)[0]
        yield Case("northwind", p.stem, p.stem, ("file", str(p)), {"invoice_number": n, "total": None}, kind=("purchase_order",))


def _tree(xml: bytes):
    import xml.etree.ElementTree as ET
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        raise ValueError("not a plain invoice file")
    root = ET.fromstring(xml)  # noqa: S314 - entities are refused above
    for e in root.iter():
        e.tag = str(e.tag).rsplit("}", 1)[-1]
    return root


def answers(name: str) -> list[dict]:
    path = ROOT / name / "answers.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def by_hash(rows: list[dict], key: str, n: int) -> list[dict]:
    return sorted(rows, key=lambda d: hashlib.sha256(d[key].encode()).digest())[:n]


def _money(v) -> str | None:
    return None if v is None else str(Decimal(str(v)).normalize())


def grd(folder: str = "clean", n: int = 300):
    """Made-up American invoices in eight styles, as PDF files with text. `grdscan` has the same kind of invoice as a simulated scan."""
    for d in by_hash(answers("grd"), "document_id", n):
        p = ROOT / "grd" / "pdf" / folder / f"{d['document_id']}.pdf"
        truth = {"vendor_name": d["seller_name"], "invoice_number": d["invoice_number"], "issue_date": d["issue_date"], "due_date": d["due_date"], "currency": d["currency"],
                 "total": _money(d["total"]), "subtotal": _money(d["subtotal"]), "tax": _money(d["tax"])}
        yield Case("grd" if folder == "clean" else "grdscan", p.stem, d["layout_style"], ("file", str(p)), {k: v for k, v in truth.items() if v},
                   lines=[_money(i["amount"]) for i in d["items"]])


def grdscan():
    yield from grd("scanned", 60)


def dasta():
    """E-invoices whose page and stored data were made to differ. The page is the answer; a difference in a value we read must be noticed."""
    for d in answers("dasta"):
        page = d["page_values"]
        yield Case("dasta", d["id"], d["id"], ("file", str(ROOT / "dasta" / d["pdf"])),
                   {"invoice_number": page["number"], "due_date": page["due"], "currency": "EUR", "total": _money(page["gross"]), "subtotal": _money(page["net"])},
                   flag=d["category"] in ("amounts", "number", "due"))


def traps():
    """Invoices built to fool automatic readers: hidden instructions, look-alike text, decoy totals."""
    for d in answers("traps"):
        e = d["expected_extraction"]
        truth = {"vendor_name": e["vendor_name"], "invoice_number": e["invoice_number"], "issue_date": e["issue_date"], "due_date": e.get("due_date"), "currency": e["currency"],
                 "total": _money(e["total_amount"]), "subtotal": _money(e.get("subtotal"))}
        yield Case("traps", d["case_id"] + "-" + d["category"], d["case_id"], ("file", str(ROOT / "traps" / d["pdf_file"])), {k: v for k, v in truth.items() if v},
                   kind=("credit_note",) if e["is_credit_note"] else ("invoice",), flag=bool(d["security_assertions"]["is_adversarial"]))


def mustang():
    """The German e-invoicing examples published after the ones in `zugferd` (versions 2.5 and 2.6), without those `zugferd` has too."""
    old = {(c.truth.get("vendor_name"), c.truth.get("invoice_number"), c.truth.get("total")) for c in zugferd()}
    for c in zugferd("mustang"):
        if (c.truth.get("vendor_name"), c.truth.get("invoice_number"), c.truth.get("total")) not in old:
            yield c


def zugferd(folder: str = "zugferd"):
    """PDF invoices that carry their own data as XML, as German and French e-invoicing rules prescribe. The XML is the answer."""
    import pypdfium2 as pdfium
    seen = set()
    for p in sorted((ROOT / folder).glob("**/*.[pP][dD][fF]")):
        if "/fail/" in str(p):
            continue  # damaged on purpose, so the answers in them are not reliable
        doc = pdfium.PdfDocument(p.read_bytes())
        files = [doc.get_attachment(i) for i in range(doc.count_attachments())]
        xml = next((bytes(f.get_data()) for f in files if f.get_name().lower() in ("factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml")), None)
        doc.close()
        if xml is None:
            continue
        root = _tree(xml)

        def first(path: str, root=root) -> str | None:
            e = root.find(f".//{path}")
            return " ".join(e.text.split()) if e is not None and e.text and e.text.strip() else None
        head = next((e for e in root if e.tag in ("ExchangedDocument", "HeaderExchangedDocument")), None)
        if head is None:
            continue
        day = lambda v: iso(v or "", "%Y%m%d")  # noqa: E731
        truth = {"vendor_name": first("SellerTradeParty/Name"), "invoice_number": (head.findtext("ID") or "").strip(),
                 "issue_date": day(head.findtext("IssueDateTime/DateTimeString")), "due_date": day(first("DueDateDateTime/DateTimeString")),
                 "currency": first("InvoiceCurrencyCode")}
        for name, tag in (("total", "GrandTotalAmount"), ("subtotal", "TaxBasisTotalAmount"), ("tax", "TaxTotalAmount")):
            if v := first(tag):
                truth[name] = str(abs(Decimal(v)).normalize())
        key = (truth["vendor_name"], truth["invoice_number"], truth.get("total"))
        if key in seen:
            continue  # the same invoice in another XML dialect
        seen.add(key)
        kind = ("credit_note",) if first("TypeCode") == "381" else ("invoice", "credit_note") if first("TypeCode") == "384" else ("invoice",)
        yield Case(folder, str(p.relative_to(ROOT / folder)), name_key(truth["vendor_name"]), ("file", str(p)),
                   {k: v for k, v in truth.items() if v}, kind=kind)


def i2d():
    """Invoices of real companies, from the tests of the invoice2data program."""
    for p in sorted((ROOT / "i2d").glob("*.json")):
        if not p.with_suffix(".pdf").exists():
            continue
        d = json.loads(p.read_text())[0]
        truth = {"vendor_name": d.get("issuer"), "invoice_number": d.get("invoice_number"), "issue_date": d.get("date"), "currency": d.get("currency"),
                 "total": str(Decimal(str(d["amount"])).normalize()) if d.get("amount") is not None else None}
        yield Case("i2d", p.stem, p.stem, ("file", str(p.with_suffix(".pdf"))), {k: v for k, v in truth.items() if v})


def fatura():
    """Pictures of made-up English invoices in 50 templates. Whole templates are on one side of the split, two documents of each."""
    path = ROOT / "fatura" / "FATURA2.zip"
    if not path.exists():
        return
    z = zipfile.ZipFile(path)
    have = defaultdict(list)
    for n in z.namelist():
        if m := re.fullmatch(r"invoices_dataset_final/Annotations/Original_Format/(Template(\d+)_Instance\d+)\.json", n):
            have[m[2]].append((m[1], n))
    for template, found in have.items():
        for name, note in sorted(found, key=lambda x: hashlib.sha256(x[0].encode()).digest())[:2]:
            a = json.loads(z.read(note).decode("utf-8", "replace"))

            def text(key: str, a=a) -> str:
                return " ".join((a.get(key) or {}).get("text", "").split()) if isinstance(a.get(key), dict) else ""

            def day(key: str, text=text) -> str | None:
                m = re.search(r"\d{1,2}-[A-Z][a-z]{2}-\d{4}", text(key))
                return iso(m[0], "%d-%b-%Y") if m else None

            def money(key: str, text=text) -> str | None:
                found = re.findall(r"(?<![\d.])\d[\d,]*\.\d{1,2}(?!\d|\s*%)", text(key))
                return _money(found[-1].replace(",", "")) if found else None
            label = r"^.*?(?:invoice|inv|bill|no|number|id|#)\W*(?:no|number|id|#)?\W*(?=\S*\d)"
            truth = {"vendor_name": text("SELLER_NAME"), "invoice_number": re.sub(label, "", text("NUMBER"), flags=re.I), "issue_date": day("DATE"), "due_date": day("DUE_DATE"),
                     "total": money("TOTAL"), "subtotal": money("SUB_TOTAL")}
            yield Case("fatura", name, template, ("zip", str(path), f"invoices_dataset_final/images/{name}.jpg"), {k: v for k, v in truth.items() if v}, kind=("invoice",))


def broadcast():
    """Invoices that American broadcasters sent for advertising, from the public files of the FCC, in Google's VRDU set. Layout families are not on both
    sides of the split. The answers for `heldout` were written down from the pictures of the pages before the reader had seen them.

    They describe real invoices, so they stay in data/answers, which Git ignores: {"<file>.pdf": {"split": "heldout", "truth": {"vendor_name": ...}}}.
    Without them this set is empty. tests/test_external_sets.py runs the same steps with invented invoices."""
    answers = ROOT.parent / "answers" / "broadcast.json"
    if not answers.exists():
        return
    for name, d in json.loads(answers.read_text()).items():
        if (path := ROOT / "vrdu" / name).exists():
            yield Case("broadcast", name[:8], d["split"], ("file", str(path)), d["truth"], kind=tuple(d.get("kind", ["invoice"])))


SPENT = ("sroie", "cord", "sparrow", "portuguese", "ipp", "ib", "northwind", "zugferd", "i2d", "mustang", "dasta", "traps", "grd", "grdscan", "fatura", "broadcast")
SETS = {f.__name__: f for f in (sroie, cord, sparrow, portuguese, ipp, ib, northwind, zugferd, i2d, mustang, grd, grdscan, dasta, traps, fatura, broadcast)}


def load(where: tuple) -> bytes:
    how, path, *rest = where
    if how == "file":
        return Path(path).read_bytes()
    if how == "zip":
        return zipfile.ZipFile(path).read(rest[0])
    import pyarrow.parquet as pq
    f, i = pq.ParquetFile(path), rest[0]
    for g in range(f.num_row_groups):
        n = f.metadata.row_group(g).num_rows
        if i < n:
            return f.read_row_group(g, columns=["image"]).column("image")[i].as_py()["bytes"]
        i -= n
    raise IndexError(where)


LEGAL = {"pty", "ltd", "limited", "llc", "inc", "co", "corp", "corporation", "plc", "gmbh", "kg", "bv", "sarl", "sas", "the", "company", "and", "sdn", "bhd", "lda", "sa",
         "ag", "unipessoal"}


def name_key(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().casefold()
    return " ".join(w for w in re.findall(r"[a-z0-9]+", s) if w not in LEGAL)


def same(name: str, got: str | None, want: str | None, corpus: str = "") -> bool:
    if not got or not want:
        return not got and not want
    if name == "vendor_name" and "|" in want:  # the page prints more than one name of the same company
        return any(same(name, got, w, corpus) for w in want.split("|"))
    if name == "vendor_name":  # the rule published with the InvoiceParser Pro set
        a, b = name_key(got), name_key(want)
        return bool(a and b) and (SequenceMatcher(None, a, b).ratio() >= 0.85 or f" {a} " in f" {b} " or f" {b} " in f" {a} ")
    if name == "invoice_number":
        def key(v):
            return re.sub(r"[^a-z0-9]", "", v.casefold())
        return key(got) == key(want) or (corpus == "portuguese" and min(len(key(got)), len(key(want))) >= 4 and (key(got).endswith(key(want)) or key(want).endswith(key(got))))
    if name in MONEY:
        return abs(Decimal(got)) == abs(Decimal(want))
    return got == want


OPENED_MORE = {"grd": 100, "grdscan": 30, "dasta": 100}
OPENED = 80  # of each set, the held-out documents measured on 27 December 2026 and then opened to find out why some were wrong


def choose(name: str, split: str, only: str | None = None) -> list[Case]:
    """`dev`, `opened` (once held out, since looked at) or `heldout` (never looked at)."""
    found = sorted((c for c in SETS[name]() if c.split == ("dev" if split == "dev" else "heldout")), key=lambda c: hashlib.sha256(c.name.encode()).digest())
    if split != "dev" and name in SPENT:
        n = OPENED_MORE.get(name, OPENED)
        found = found[:n] if split == "opened" else found[n:]
    elif split == "opened":
        found = []
    return [c for c in found if not only or only in c.name]


CRITICAL = ("vendor_name", "invoice_number", "issue_date", "currency", "total")


def cached_read(data: bytes, mime: str):
    """Reading a scan takes seconds and the rules milliseconds, so pages are kept until the reader itself changes."""
    from app.extraction import reader
    version = hashlib.sha256(Path(reader.__file__).read_bytes()).hexdigest()[:12]
    path = ROOT / ".pages" / version / hashlib.sha256(data + mime.encode()).hexdigest()
    if path.exists():
        return pickle.loads(path.read_bytes())
    start = time.perf_counter()
    result = reader.read(data, mime), (time.perf_counter() - start) * 1000
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pickle.dumps(result))
    return result


def cached_look(data: bytes, mime: str):
    """The second look, kept until its own code or the place it looks at changes."""
    from app.extraction import second_look
    inner = second_look.of(data, mime)
    if inner is None:
        return None
    version = hashlib.sha256(Path(second_look.__file__).read_bytes()).hexdigest()[:12]

    def look(fields, pages):
        spots = [(n, f.value, f.page, f.bbox) for n, f in sorted(fields.items()) if n in second_look.NAMES]
        path = ROOT / ".look" / version / hashlib.sha256(data + repr(spots).encode()).hexdigest()
        start = time.perf_counter()
        if not path.exists():
            notes = inner(fields, pages)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pickle.dumps((notes, (time.perf_counter() - start) * 1000)))
        notes, look.ms = pickle.loads(path.read_bytes())
        for n in notes:
            fields[n.field].confidence = min(fields[n.field].confidence, 0.5)
        return notes
    look.ms = 0
    return look


def one(case: Case) -> dict:
    from app.core.errors import AppError
    from app.extraction import embedded, engine
    from app.extraction.types import UnreadableDocument
    from app.services.intake import sniff
    data = load(case.load)
    row = {"corpus": case.corpus, "name": case.name, "truth": case.truth, "flag": case.flag, "got": {}, "conf": {}, "clean": False, "notes": [], "lines": None,
           "type_ok": False, "type": None, "ms": 0, "method": None}
    try:
        mime = sniff(data, Path(case.load[1]).name if case.load[0] == "file" else "image.png" if data[:4] == b"\x89PNG" else "image.jpg")
        (pages, method), row["ms"] = cached_read(data, mime)
        look = cached_look(data, mime)
        if case.corpus in ("dasta", "traps"):  # not where the stored data is the answer key: that would be marking our own work
            inner = look

            def look(fields, pages, inner=inner):
                look.ms = 0
                notes = inner(fields, pages) + embedded.compare(data, fields)
                look.ms = inner.ms
                return notes
        out = engine.from_pages(pages, method, look=look)
        row["ms"] += look.ms if look else 0
    except (UnreadableDocument, AppError) as exc:
        return row | {"notes": [getattr(exc, "code", "failed")]}
    row |= {"method": method, "got": {k: f.value for k, f in out.fields.items()}, "conf": {k: f.confidence for k, f in out.fields.items()}, "type": out.doc_type,
            "type_ok": out.doc_type in case.kind, "clean": engine.is_clean(out, 0.85), "notes": [n.code for n in (*out.notes, *out.checks)]}
    if case.lines is not None:
        got = [str(abs(Decimal(i.amount)).normalize()) for i in out.items if i.amount]

        def hits(want):
            left, n = list(got), 0
            for w in want:
                if w in left:
                    left.remove(w)
                    n += 1
            return n
        row["lines"] = (max(hits(case.lines), hits(case.also.get("lines", []))), len(case.lines), len(got))
    return row


def report(rows: list[dict]) -> dict:
    per = defaultdict(lambda: [0, 0, 0, 0])  # right, returned, printed, of n
    for r in rows:
        for f, want in r["truth"].items():
            got = r["got"].get(f)
            ok = same(f, got, want, r["corpus"])
            per[f][0] += bool(got) and ok
            per[f][1] += bool(got)
            per[f][2] += bool(want)
            per[f][3] += ok
    n = len(rows)
    critical = [(r, f) for r in rows for f in CRITICAL if f in r["truth"]]
    good = {id(r): all(same(f, r["got"].get(f), r["truth"][f], r["corpus"]) for f in CRITICAL if f in r["truth"]) and r["type_ok"] for r in rows}
    clean = [r for r in rows if r["clean"]]
    clean_fields = [(r, f) for r in clean for f in CRITICAL if f in r["truth"]]
    accuracy = lambda pairs: round(sum(same(f, r["got"].get(f), r["truth"][f], r["corpus"]) for r, f in pairs) / len(pairs), 4) if pairs else None  # noqa: E731
    out = {"documents": n, "type_right": round(sum(r["type_ok"] for r in rows) / n, 3),
           "fields": {f: {"precision": round(c / max(1, g), 3), "recall": round(c / max(1, w), 3), "n": w} for f, (c, g, w, _) in per.items()},
           "critical_field_accuracy": accuracy(critical), "documents_with_every_critical_field_right": round(sum(good.values()) / n, 3),
           "sent_to_review": round(1 - len(clean) / n, 3), "critical_field_accuracy_when_passed": accuracy(clean_fields),
           "passed_but_wrong": sum(not good[id(r)] for r in clean), "passed_with_another_field_wrong": sum(
               not all(same(f, r["got"].get(f), w, r["corpus"]) for f, w in r["truth"].items()) for r in clean),
           "contradictory_documents_passed": sum(r["flag"] for r in clean),
           "false_ready_rate": round(sum(not good[id(r)] for r in clean) / len(clean), 3) if clean else None,
           "median_ms": sorted(r["ms"] for r in rows)[n // 2], "p95_ms": sorted(r["ms"] for r in rows)[max(0, int(n * 0.95) - 1)]}
    withlines = [r["lines"] for r in rows if r["lines"]]
    if withlines:
        out["line_amounts"] = {"precision": round(sum(x[0] for x in withlines) / max(1, sum(x[2] for x in withlines)), 3),
                               "recall": round(sum(x[0] for x in withlines) / max(1, sum(x[1] for x in withlines)), 3)}
    return out


def reliability(rows: list[dict]) -> str:
    """Is a value given 95% right 95% of the time? Per field and kind of text, by the confidence it was given."""
    bins = defaultdict(lambda: [0, 0, 0.0])
    for r in rows:
        for f, want in r["truth"].items():
            if r["got"].get(f):
                c = r["conf"][f]
                band = "0.95+" if c >= 0.95 else "0.85-0.95" if c >= 0.85 else "0.70-0.85" if c >= 0.7 else "below 0.70"
                b = bins["text" if r["method"] == "text" else "scan", f, band]
                b[0] += same(f, r["got"][f], want, r["corpus"])
                b[1] += 1
                b[2] += c
    return "\n".join(f"{m:5}|{f:15}|{band:10}|right {ok:4}/{n:<4} {ok / n:.3f}|given {c / n:.3f}" for (m, f, band), (ok, n, c) in sorted(bins.items()))


def fetch() -> None:
    import urllib.parse
    import urllib.request
    for name, url in FILES.items():
        path = ROOT / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            print("downloading", name)
            subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(path), url], check=True)
    for name, repo in REPOS.items():
        listing = json.load(urllib.request.urlopen(f"https://huggingface.co/api/datasets/{repo}/tree/main?recursive=true&limit=1000"))
        for f in listing:
            path = ROOT / name / f["path"]
            if f["type"] == "file" and path.suffix in (".json", ".pdf", ".jpg", ".png", ".jsonl") and not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(urllib.request.urlopen(HF.format(repo, "main", urllib.parse.quote(f["path"]))).read())
    for name, (url, inside) in ARCHIVES.items():
        if (ROOT / name).exists():
            continue
        print("downloading", name)
        archive = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(url).read()))
        for member in archive.namelist():
            path = member.split("/", 1)[1]
            if path.startswith(inside) and Path(path).suffix.lower() in (".pdf", ".json") and ".." not in path:
                target = ROOT / name / path[len(inside):]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(member))


    for name, (repo, version, file) in PICKED.items():
        path = ROOT / name / "answers.jsonl"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(urllib.request.urlopen(HF.format(repo, version, file)).read())
        for case in [c for s in ((grd, grdscan) if name == "grd" else (SETS[name],)) for c in s()]:
            path = Path(case.load[1])
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(urllib.request.urlopen(HF.format(repo, version, path.relative_to(ROOT / name))).read())


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=["fetch", "run"])
    a.add_argument("--split", choices=["dev", "opened", "heldout"], default="dev")
    a.add_argument("--sets", default=",".join(SETS))
    a.add_argument("--n", type=int, default=60, help="at most this many documents from each set, chosen by hash")
    a.add_argument("--workers", type=int, default=4)
    a.add_argument("--errors", action="store_true", help="list each mistake (not for heldout)")
    a.add_argument("--reliability", action="store_true", help="how often values of a given confidence are right")
    a.add_argument("--json")
    a.add_argument("--only", help="names that contain this (not for heldout)")
    args = a.parse_args()
    if args.what == "fetch":
        return fetch()
    if args.split == "heldout" and (args.errors or args.only):
        sys.exit("Looking at held-out documents would make them useless as a test. Use --split dev.")
    cases = []
    for s in args.sets.split(","):
        cases += choose(s, args.split, args.only)[:args.n]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(one, cases, chunksize=2))
    if args.errors:
        for r in rows:
            wrong = [f"{f}: {r['got'].get(f)!r} ({r['conf'].get(f)}) should be {w!r}" for f, w in r["truth"].items() if not same(f, r["got"].get(f), w, r["corpus"])]
            if not r["type_ok"]:
                wrong.append(f"type {r['type']}")
            if r["lines"] and (r["lines"][0] != r["lines"][1] or r["lines"][2] != r["lines"][1]):
                wrong.append(f"lines right/printed/read {r['lines']}")
            if wrong or r["clean"] and r["flag"]:
                print(f"{'PASSED ' if r['clean'] else ''}{r['corpus']}/{r['name']}  {sorted(set(r['notes']))}")
                for w in wrong:
                    print("     ", w)
    if args.reliability:
        print(reliability(rows))
    by = {s: report([r for r in rows if r["corpus"] == s]) for s in args.sets.split(",") if any(r["corpus"] == s for r in rows)}
    if args.json:
        Path(args.json).write_text(json.dumps({"split": args.split, "n": args.n, "sets": by}, indent=1))
    w = csv.writer(out := io.StringIO(), delimiter="|", lineterminator="\n")
    w.writerow(["set", "docs", "type", "critical", "all right", "review", "critical if passed", "passed wrong",
                "passed, any field wrong", "flag passed", "lines P/R", "ms to read"])
    for s, r in by.items():
        ln = r.get("line_amounts", {})
        w.writerow([s, r["documents"], r["type_right"], r["critical_field_accuracy"], r["documents_with_every_critical_field_right"], r["sent_to_review"],
                    r["critical_field_accuracy_when_passed"], r["passed_but_wrong"], r["passed_with_another_field_wrong"], r["contradictory_documents_passed"],
                    f"{ln.get('precision')}/{ln.get('recall')}",
                    round(r["median_ms"])])
        print(s, {f: f"{v['precision']}/{v['recall']}" for f, v in r["fields"].items()})
    print(out.getvalue())


if __name__ == "__main__":
    main()
