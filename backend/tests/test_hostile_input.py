"""What a malicious customer, visitor or supplier could send. Nothing here may cause a server error, a long wait or a silent wrong value."""
import io
import os
import struct
import subprocess
import sys
import time
import zipfile
import zlib
from urllib.parse import quote

import pytest
from openpyxl import Workbook
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from app.extraction import pdf, reader, rules
from app.extraction.types import UnreadableDocument
from app.main import app
from tests.conftest import Api
from tests.test_safeguards import HEAD, LINES, SUMS, page
from tests.test_tenant_isolation import PUBLIC

ODD = ["", "\x00", "'; DROP TABLE documents;--", "../../etc/passwd", "%00", "\U0001f600" * 50, "9" * 400, "-1", "NaN", "null", "{{7*7}}", "<script>alert(1)</script>", "\u202e"]
PERSONAL = ("/me", "/auth/", "/organizations", "/invitations/accept", "/invitations/preview", "/contact", "/billing/webhook")


def filled(path: str, value: str) -> str:
    while "{" in path:
        path = path[:path.index("{")] + value + path[path.index("}") + 1:]
    return path.removeprefix("/api/v1")


def routes():
    for path, methods in app.openapi()["paths"].items():
        for method, spec in methods.items():
            yield method.upper(), path, spec


def test_no_input_causes_a_server_error(owner):
    """Every route, with odd ids, odd query values and odd bodies. 5xx would mean input reached code that did not expect it."""
    tried = 0
    for method, path, spec in routes():
        if path.endswith(("/logout", "/auth/logout-all")) or method == "DELETE" and "{" not in path:
            continue
        names = [p["name"] for p in spec.get("parameters", []) if p["in"] == "query"]
        for n, odd in enumerate(ODD):
            where = filled(path, quote(odd, safe="") or "x") if "{" in path else path.removeprefix("/api/v1")
            query = dict.fromkeys(names, odd)
            body = [None, [], {}, "text", 1, {"version": odd, "name": odd, "email": odd, "question": odd, "url": odd}][n % 6]
            kw = {} if method == "GET" else {"json": body}
            r = owner.call(method, where, params=query, **kw)
            assert r.status_code < 500 or r.status_code == 503, (method, path, odd[:20], r.status_code, r.text[:200])
            tried += 1
    assert tried > 500


def test_a_viewer_can_change_nothing(owner, join, invoice, sql):
    """Walks the route table: a new route that forgets its permission check fails here."""
    doc = owner.add(invoice()[0])
    viewer = join("viewer")
    ids = {"document_id": doc["id"], "user_id": owner.get("/members").json()[0]["user_id"], "provider": "quickbooks", "page": "1"}
    before = sql("SELECT count(*), max(xmin::text) FROM documents")[0]
    refused = 0
    for method, path, _ in routes():
        if method == "GET" or PUBLIC.search(path) or any(path.removeprefix("/api/v1").startswith(p) for p in PERSONAL) or path.endswith("/ask"):
            continue
        r = viewer.call(method, path.removeprefix("/api/v1").format_map(type("D", (dict,), {"__missing__": lambda *_: doc["id"]})(ids)), json={})
        assert r.status_code in (403, 422), (method, path, r.status_code, r.text[:150])
        refused += r.status_code == 403
    assert refused >= 20 and before == sql("SELECT count(*), max(xmin::text) FROM documents")[0]


def workbook(change) -> bytes:
    plain, out = io.BytesIO(), io.BytesIO()
    book = Workbook()
    book.active.append(["Description", "Amount"])
    book.save(plain)
    with zipfile.ZipFile(plain) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for name in src.namelist():
            dst.writestr(name, change(name, src.read(name)))
    return out.getvalue()


def test_workbook_that_reads_a_local_file(owner):
    """An XML entity that would pull a file from the server into the document."""
    def add(name, data):
        if name != "xl/worksheets/sheet1.xml":
            return data
        text = data.decode()
        start = text.index("<worksheet")
        return (text[:start] + '<!DOCTYPE x [<!ENTITY f SYSTEM "file:///etc/passwd">]>' + text[start:]).replace(
            "<sheetData>", '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>&f;</t></is></c></row>').encode()
    r = owner.upload(("x.xlsx", workbook(add)))
    assert "root:" not in r.text and all("root:" not in owner.get(f"/documents/{d['id']}").text for d in owner.get("/documents").json()["items"])


def test_workbook_that_grows_enormously(owner):
    bomb = workbook(lambda n, d: d if n != "xl/worksheets/sheet1.xml" else d.replace(b"</sheetData>", b" " * 400_000_000 + b"</sheetData>"))
    assert len(bomb) < 2_000_000
    start = time.monotonic()
    r = owner.upload(("bomb.xlsx", bomb))
    assert r.status_code < 500 and time.monotonic() - start < 20
    assert all(d["status"] != "approved" for d in owner.get("/documents").json()["items"])


def drawn(paint) -> bytes:
    out = io.BytesIO()
    c = Canvas(out, (14_000, 842))
    paint(c)
    c.save()
    return out.getvalue()


SLOW = ["Total: " + "1," * 7_000, "Invoice No " * 1_300, "-" * 14_000, "1 " * 7_000, "a@" * 7_000, "Total " + " " * 14_000 + "x", "12/12/" * 2_300,
        "GmbH " * 2_800, "1.234,56 " * 1_600, "14 March " * 1_600, "a.b." * 3_500, "(" * 14_000]


@pytest.mark.parametrize("line", SLOW)
def test_text_made_to_be_slow(line):
    """A page that is as full as we allow, of text that patterns could trip over."""
    def paint(c):
        for i, text in enumerate(["INVOICE of a made up company in a made up town", line, "Total: 10.00"]):
            c.setFont("Helvetica", 0.4)
            c.drawString(20, 800 - 20 * i, text)
    pages, _ = reader.read(drawn(paint), "application/pdf")
    start = time.process_time()
    rules.extract(pages)
    assert time.process_time() - start < 10


def test_a_page_with_impossibly_much_text_is_refused():
    with pytest.raises(UnreadableDocument, match="more text"):
        reader.read(drawn(lambda c: (c.setFont("Helvetica", 0.4), c.drawString(20, 800, "Invoice No " * 4_000))), "application/pdf")


def test_a_formula_as_a_name_stays_text(owner):
    doc = owner.add(page(*HEAD, *LINES, *SUMS))
    detail = owner.get(f"/documents/{doc['id']}").json()
    r = owner.call("PATCH", f"/documents/{doc['id']}", json={"version": detail["version"], "fields": {"vendor_name": "=cmd|' /C calc'!A0"}})
    assert r.status_code == 200, r.text
    r = owner.post(f"/documents/{doc['id']}/approve", {"version": r.json()["version"], "acknowledge_issues": True})
    assert r.status_code == 200, r.text
    assert "'=cmd" in owner.get("/documents/export?format=csv").text


def test_huge_and_nested_requests_are_refused():
    stranger = Api("x@y.example")
    deep = "[" * 100_000 + "]" * 100_000
    r = stranger.http.post("/api/v1/auth/login", content=deep, headers={"Content-Type": "application/json"})
    assert r.status_code in (400, 403, 413, 422), r.status_code



def bare_pdf(*objects: bytes) -> bytes:
    out, at = b"%PDF-1.5\n", []
    for i, o in enumerate((b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>", *objects), 1):
        at.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, o)
    table = b"".join(b"%010d 00000 n \n" % a for a in at)
    return out + b"xref\n0 %d\n0000000000 65535 f \n%strailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(at) + 1, table, len(at) + 1, len(out))


def stream(head: bytes, body: bytes) -> bytes:
    return b"<<%s/Length %d>>stream\n%s\nendstream" % (head, len(body), body)


def endless_pdf() -> bytes:
    """Three kilobytes that draw ten times ten times ten ... rectangles."""
    form = b"/Type/XObject/Subtype/Form/BBox[0 0 600 800]"
    page = b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 800]/Resources<</XObject<</F 5 0 R>>>>/Contents 4 0 R>>"
    nested = [stream(form + b"/Resources<</XObject<</F %d 0 R>>>>" % (6 + i), b"/F Do " * 10) for i in range(12)]
    return bare_pdf(page, stream(b"", b"/F Do"), *nested, stream(form, b"0 0 5 5 re f"))


def test_a_pdf_that_never_finishes_is_stopped_and_the_next_one_is_read(monkeypatch):
    monkeypatch.setattr(pdf, "WORDS_SECONDS", 2)
    monkeypatch.setattr(pdf, "PICTURE_SECONDS", 2)
    start = time.monotonic()
    with pytest.raises(UnreadableDocument, match="too long"):
        reader.read(endless_pdf(), "application/pdf")
    with pytest.raises(UnreadableDocument, match="too long"):
        reader.picture(endless_pdf(), "application/pdf", 1)
    assert time.monotonic() - start < 10
    assert reader.read(page(*HEAD, *LINES, *SUMS), "application/pdf")[1] == "text"


def test_a_file_that_crashes_the_pdf_library_fails_alone():
    good = page(*HEAD, *LINES, *SUMS)
    pdf.words(good)
    helper = pdf._helper
    helper.kill()  # what a crash looks like from outside
    helper.wait()
    assert pdf.words(good) and pdf._helper is not helper


def test_the_process_that_opens_pdfs_has_no_secrets():
    """It imports nothing of ours and is started without our settings."""
    pdf.words(page(*HEAD, *LINES, *SUMS))
    assert "ENCRYPTION_KEY" in os.environ
    shown = subprocess.run(["ps", "-E", "-ww", "-o", "command=", "-p", str(pdf._helper.pid)] if sys.platform == "darwin" else
                           ["cat", f"/proc/{pdf._helper.pid}/environ"], capture_output=True, text=True, check=True).stdout
    assert shown and "ENCRYPTION_KEY" not in shown and "DATABASE_URL" not in shown
    source = (pdf.Path(pdf.__file__).parent / "pdf_helper.py").read_text()
    assert "from app" not in source and "import app" not in source


def test_a_huge_picture_inside_a_small_pdf_is_survived():
    packed = zlib.compressobj(9)
    body = b"".join(packed.compress(bytes(1 << 20)) for _ in range(412)) + packed.flush()  # 12,000 by 12,000 points
    image = b"/Type/XObject/Subtype/Image/Width 12000/Height 12000/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/FlateDecode"
    page_of = b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 800]/Resources<</XObject<</I 5 0 R>>>>/Contents 4 0 R>>"
    small = bare_pdf(page_of, stream(b"", b"600 0 0 800 0 0 cm /I Do"), stream(image, body))
    assert len(small) < 1_000_000
    with pytest.raises(UnreadableDocument):
        reader.read(small, "application/pdf")


def png(width: int, height: int, *extra: bytes) -> bytes:
    def part(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)) + b"".join(part(b"zTXt", e) for e in extra) + \
        part(b"IDAT", zlib.compress(bytes(1000))) + part(b"IEND", b"")


def test_pictures_that_unpack_enormously_are_refused():
    with pytest.raises(UnreadableDocument, match="too many pixels"):
        reader.read(png(25_000, 25_000), "image/png")
    with pytest.raises(UnreadableDocument):
        reader.read(png(9, 9, b"a\0\0" + zlib.compress(bytes(200_000_000), 9)), "image/png")


def test_the_open_flaw_in_pillow_cannot_be_reached(owner):
    """CVE-2026-137940 needs PIL.ImageMath and a TIFF. We use neither; this fails if that ever changes."""
    out = io.BytesIO()
    Image.new("I", (20, 20)).save(out, "TIFF")
    for name in ("a.tiff", "a.png", "a.pdf"):
        r = owner.upload((name, out.getvalue()))
        assert [x["outcome"] for x in r.json()] == ["rejected"], r.text
    with pytest.raises(UnreadableDocument):
        reader.read(out.getvalue(), "image/png")
    code = "import app.extraction.engine, app.extraction.reader as r, sys; r.engine(); print('PIL.ImageMath' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip().endswith("False")
