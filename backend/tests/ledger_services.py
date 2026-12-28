"""Local stand-ins for QuickBooks Online, Xero and Google, written from their published documentation.

They keep state and enforce the rules that matter: refresh tokens work once, repeated request keys return the first
answer, and a request can be carried out without its answer ever arriving. They are not the real services.
"""
import json
import re
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit


class Ledgers:
    def __init__(self):
        self.access, self.refresh = set(), set()
        self.issued = 0
        self.calls: list[tuple[str, str, dict | None]] = []
        self.bills, self.credits, self.vendors = [], [], []       # QuickBooks
        self.invoices, self.credit_notes = [], []                 # Xero
        self.tenants = [{"id": "c1", "tenantId": "t-1", "tenantType": "ORGANISATION", "tenantName": "Maple Florist"}]
        self.rows: dict[str, list] = {}                           # Google
        self.sheets: dict[str, str] = {}
        self.keys: dict[str, dict] = {}
        self.country, self.multicurrency, self.demo = "US", False, True
        self.fail: list = []       # next creations: a status code, or "lost" (carried out, but no answer)
        self.revoked: list[str] = []
        self.scope = None
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def tokens(self) -> dict:
        self.issued += 1
        a, r = f"access-{self.issued}", f"refresh-{self.issued}"
        self.access, self.refresh = {a}, {r}
        return {"access_token": a, "refresh_token": r, "expires_in": 3600, "token_type": "bearer"} | ({"scope": self.scope} if self.scope else {})

    def _handler(outer):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def reply(self, code, body=None, headers=None):
                data = json.dumps(body).encode() if body is not None else b""
                self.send_response(code)
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self.handle_any()

            do_POST = do_PUT = do_DELETE = do_GET

            def handle_any(self):
                parts = urlsplit(self.path)
                path, query = unquote(parts.path), {k: v[0] for k, v in parse_qs(parts.query).items()}
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                form = "form-urlencoded" in (self.headers.get("Content-Type") or "")
                body = {k: v[0] for k, v in parse_qs(raw.decode()).items()} if form else json.loads(raw) if raw else None
                outer.calls.append((self.command, path, body))
                if path == "/token":
                    if not (self.headers.get("Authorization") or "").startswith("Basic "):
                        return self.reply(401, {"error": "invalid_client"})
                    if body["grant_type"] == "refresh_token" and body["refresh_token"] not in outer.refresh or body.get("code") == "bad":
                        return self.reply(400, {"error": "invalid_grant"})
                    return self.reply(200, outer.tokens())
                if path == "/revoke":
                    outer.revoked.append(body["token"])
                    outer.access, outer.refresh = set(), set()
                    return self.reply(200)
                if (self.headers.get("Authorization") or "").removeprefix("Bearer ") not in outer.access:
                    return self.reply(401, {"error": "unauthorized"})
                creating = self.command in ("POST", "PUT")
                failure = outer.fail.pop(0) if creating and outer.fail else None
                if failure == 429:
                    return self.reply(429, {}, {"Retry-After": "7200"})
                if isinstance(failure, int):
                    return self.reply(failure, {"Fault": {"Error": [{"Message": "Bad", "Detail": "Business Validation Error: the period is closed", "code": "6200"}]}})
                key = query.get("requestid") or self.headers.get("Idempotency-Key")
                if creating and key and key in outer.keys:
                    return self.reply(200, outer.keys[key])
                code, answer = outer.answer(self.command, path, query, body, self.headers)
                if creating and key and code == 200:
                    outer.keys[key] = answer
                if failure == "lost":
                    self.close_connection = True
                    return None
                return self.reply(code, answer)
        return Handler

    def answer(self, method, path, q, body, headers):
        if path.startswith("/v3/company/"):
            return self.quickbooks(path.split("/")[-1], q, body)
        if path == "/connections" or path.startswith("/connections/"):
            if method == "DELETE":
                self.tenants = [t for t in self.tenants if t["id"] != path.split("/")[-1]]
                return 200, None
            return 200, self.tenants
        if path.startswith("/api.xro/2.0/"):
            return self.xero(path.split("/")[-1], q, body, headers["xero-tenant-id"])
        return self.google(method, path, q, body)

    def quickbooks(self, what, q, body):
        if what == "query":
            entity, where = re.match(r"select \* from (\w+)(?: where (.*?))? maxresults 1000$", q["query"]).groups()
            rows = {"CompanyInfo": [{"CompanyName": "Sandbox Company", "Country": self.country}],
                    "Preferences": [{"CurrencyPrefs": {"HomeCurrency": {"value": "USD"}, "MultiCurrencyEnabled": self.multicurrency}}],
                    "Account": [{"Id": "7", "Name": "Office", "FullyQualifiedName": "Office"}, {"Id": "8", "Name": "Travel"}],
                    "TaxCode": [{"Id": "5", "Name": "20% S"}], "Vendor": self.vendors, "Bill": self.bills, "VendorCredit": self.credits}[entity]
            if where and entity in ("Vendor", "Bill", "VendorCredit"):
                name, value = re.match(r"(\w+) = '(.*)'$", where).groups()
                rows = [r for r in rows if r.get(name) == value.replace("\\'", "'")]
            return 200, {"QueryResponse": {entity: rows} if rows else {}}
        made = body | {"Id": str(100 + len(self.vendors) + len(self.bills) + len(self.credits))}
        if what == "vendor":
            self.vendors.append(made)
            return 200, {"Vendor": made}
        made["TotalAmt"] = round(sum(line["Amount"] for line in body["Line"]) + body.get("TxnTaxDetail", {}).get("TotalTax", 0), 2)
        name, store = ("Bill", self.bills) if what == "bill" else ("VendorCredit", self.credits)
        store.append(made)
        return 200, {name: made}

    def xero(self, what, q, body, tenant):
        if what == "Organisation":
            name = next(t["tenantName"] for t in self.tenants if t["tenantId"] == tenant)
            return 200, {"Organisations": [{"Name": name, "BaseCurrency": "USD", "CountryCode": "NZ", "IsDemoCompany": self.demo}]}
        if what == "Accounts":
            return 200, {"Accounts": [{"Code": "400", "Name": "Advertising"}, {"Name": "No code"}]}
        if what == "TaxRates":
            return 200, {"TaxRates": [{"TaxType": "INPUT2", "Name": "15% GST on Expenses", "Status": "ACTIVE", "CanApplyToExpenses": True},
                                      {"TaxType": "OLD", "Name": "Old", "Status": "DELETED", "CanApplyToExpenses": True}]}
        store, id_, number = (self.credit_notes, "CreditNoteID", "CreditNoteNumber") if what == "CreditNotes" else (self.invoices, "InvoiceID", "InvoiceNumber")
        if body is None:
            wanted = re.search(number + r'=="([^"]*)"$', q["where"])[1]
            return 200, {what: [i for i in store if i.get(number) == wanted]}
        made = body | {id_: str(uuid.uuid4()), "Total": round(sum(i["UnitAmount"] + i.get("TaxAmount", 0) for i in body["LineItems"]), 2)}
        store.append(made)
        return 200, {what: [made]}

    def google(self, method, path, q, body):
        if path == "/v4/spreadsheets":
            sheet = f"sheet-{len(self.sheets) + 1}"
            self.sheets[sheet], self.rows[sheet] = body["properties"]["title"], []
            return 200, {"spreadsheetId": sheet, "properties": {"title": self.sheets[sheet]}}
        sheet = path.split("/")[3]
        if sheet not in self.sheets:
            return 404, {"error": {"code": 404, "message": "Requested entity was not found."}}
        if path.endswith(":append"):
            assert q["valueInputOption"] == "RAW"
            self.rows[sheet] += body["values"]
            return 200, {}
        if "/values/" in path:
            return 200, {"values": [r[:1] for r in self.rows[sheet]]}
        return 200, {"spreadsheetId": sheet, "properties": {"title": self.sheets[sheet]}, "sheets": [{"properties": {"title": "Documents"}}]}
