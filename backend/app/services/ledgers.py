"""QuickBooks Online, Xero and Google Sheets: the requests each one needs, and nothing about our own records.

Only unpaid bills, credits and spreadsheet rows are ever created. There is no code here that pays, approves or deletes.
Checked against the providers' published documentation, and tested against local stand-ins. Not yet against a sandbox.
"""
import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import quote, urlencode

import httpx

from app.core.config import get_settings
from app.models import AccountingConnection, Document
from app.services import exports

URLS = {
    "quickbooks": {"authorize": "https://appcenter.intuit.com/connect/oauth2",
                   "token": "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer",
                   "revoke": "https://developer.api.intuit.com/v2/oauth2/tokens/revoke",
                   "api": "https://quickbooks.api.intuit.com", "sandbox": "https://sandbox-quickbooks.api.intuit.com"},
    "xero": {"authorize": "https://login.xero.com/identity/connect/authorize",
             "token": "https://identity.xero.com/connect/token", "api": "https://api.xero.com"},
    "google_sheets": {"authorize": "https://accounts.google.com/o/oauth2/v2/auth",
                      "token": "https://oauth2.googleapis.com/token", "revoke": "https://oauth2.googleapis.com/revoke",
                      "api": "https://sheets.googleapis.com"},
}
CENT = Decimal("0.01")


class Refused(Exception):
    """The provider understood and said no. Sending the same thing again would not help."""


class TryLater(Exception):
    """No clear answer. `clean` means the provider certainly did nothing with the request."""

    def __init__(self, message: str, after: int | None = None, clean: bool = False):
        super().__init__(message)
        self.after, self.clean = after, clean


class Unauthorized(Exception):
    """The access token was not accepted."""


class Reconnect(Exception):
    """The permission has ended. A person has to connect again."""


@dataclass
class Tokens:
    access: str
    refresh: str
    expires_at: datetime


@dataclass
class Sent:
    id: str
    url: str
    note: str | None = None


@dataclass
class Company:
    id: str
    name: str
    settings: dict = field(default_factory=dict)


@dataclass
class Job:
    """One document on its way to one company."""
    token: str
    conn: AccountingConnection
    doc: Document
    key: str            # the same for every retry of the same request
    maybe_sent: bool    # an earlier try ended without a clear answer

    def request_key(self, body: dict) -> str:
        return hashlib.sha256((self.key + json.dumps(body, sort_keys=True)).encode()).hexdigest()[:40]


def _http(method: str, url: str, **kw) -> httpx.Response:
    creating = method in ("POST", "PUT")
    try:
        with httpx.Client(timeout=20, follow_redirects=False) as client:
            r = client.request(method, url, **kw)
    except httpx.ConnectError as exc:
        raise TryLater("Could not connect", clean=True) from exc
    except httpx.HTTPError as exc:
        raise TryLater("No answer in time", clean=not creating) from exc
    if r.status_code == 429:
        wait = r.headers.get("retry-after", "")
        raise TryLater("Asked us to slow down", after=min(int(wait), 86400) if wait.isdigit() else 60, clean=True)
    if r.status_code >= 500:
        raise TryLater(f"Is having trouble (error {r.status_code})", clean=not creating)
    return r


def _json(r: httpx.Response) -> dict | list:
    try:
        return json.loads(r.content, parse_float=Decimal) if r.content else {}
    except ValueError as exc:
        raise TryLater("Gave an answer that could not be read") from exc


def number(value: Decimal) -> float:
    """JSON has no decimal type. Send the number only if it survives the trip exactly."""
    out = float(value)
    if Decimal(repr(out)) != value:
        raise Refused(f"The amount {value} has too many digits to send exactly")
    return out


def _bill(doc: Document) -> tuple[list[tuple[str, Decimal]], Decimal, Decimal]:
    """(lines without tax, tax, total). The lines and the tax always add up to the approved total."""
    values = {f.name: f.value for f in doc.fields}

    def money(name: str) -> Decimal:
        try:
            return Decimal(values.get(name) or 0)
        except InvalidOperation:
            return Decimal(0)

    total, tax = doc.total, money("tax")
    if total is None or not doc.vendor_name or not doc.currency:
        raise Refused("The document has no supplier, currency or total")
    sign = -1 if total < 0 else 1  # some credit notes are printed with negative amounts
    rows = [(i.description or f"Line {n}", i.amount) for n, i in enumerate(doc.line_items, 1) if i.amount]
    rows += [(label, amount) for label, amount in (("Shipping", money("shipping")), ("Discount", -abs(money("discount")))) if amount]
    if not doc.line_items or any(i.amount is None for i in doc.line_items) or sum(a for _, a in rows) + tax != total:
        # The lines do not explain the total by themselves (tax-inclusive prices, for example): send one line.
        rows = [(f"{'Credit note' if doc.doc_type == 'credit_note' else 'Invoice'} {doc.invoice_number or ''}".strip(), total - tax)]
    return [(d[:1000], a * sign) for d, a in rows if a], tax * sign, total * sign


def _total_note(theirs, ours: Decimal, who: str) -> str | None:
    if theirs is None or abs(Decimal(str(theirs)) - ours) < CENT:
        return None
    return f"{who} shows a total of {theirs}, but the document says {ours}. Check the tax there."


def _document_link(doc: Document) -> str:
    return f"{get_settings().app_url}/app/documents/{doc.id}"


class Provider:
    name: str
    label: str
    scope: str
    doc_types: tuple[str, ...] = ("invoice", "credit_note")
    needs_account = True
    extra: dict = {}

    @property
    def credentials(self) -> tuple[str, str] | None:
        s = get_settings()
        prefix = self.name.split("_")[0]
        client_id, secret = getattr(s, f"{prefix}_client_id"), getattr(s, f"{prefix}_client_secret")
        return (client_id, secret.get_secret_value()) if client_id and secret else None

    @property
    def redirect_uri(self) -> str:
        return f"{get_settings().app_url}/app/connect/{self.name.replace('_', '-')}"

    @property
    def api(self) -> str:
        return URLS[self.name]["api"]

    def authorize_url(self, state: str) -> str:
        return URLS[self.name]["authorize"] + "?" + urlencode({
            "response_type": "code", "client_id": self.credentials[0], "redirect_uri": self.redirect_uri,
            "scope": self.scope, "state": state, **self.extra}, quote_via=quote)

    def _token(self, **data) -> Tokens:
        r = _http("POST", URLS[self.name]["token"], data=data, auth=self.credentials, headers={"Accept": "application/json"})
        if r.status_code in (400, 401, 403):
            raise Reconnect
        body = _json(r)
        if r.status_code != 200 or not body.get("access_token"):
            raise TryLater(f"Did not issue access (error {r.status_code})")
        granted = body.get("scope")
        if self.name == "google_sheets" and granted is not None and self.scope not in granted.split():
            raise Reconnect  # Google lets people leave the box unticked
        refresh = body.get("refresh_token") or data.get("refresh_token")
        if not refresh:
            raise Reconnect
        return Tokens(body["access_token"], refresh, datetime.now(UTC) + timedelta(seconds=int(body.get("expires_in", 1800))))

    def exchange(self, code: str) -> Tokens:
        return self._token(grant_type="authorization_code", code=code, redirect_uri=self.redirect_uri)

    def refresh(self, refresh_token: str) -> Tokens:
        return self._token(grant_type="refresh_token", refresh_token=refresh_token)

    def _call(self, method: str, url: str, token: str, headers: dict | None = None, **kw) -> dict | list:
        r = _http(method, url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json", **(headers or {})}, **kw)
        if r.status_code == 401:
            raise Unauthorized
        if r.status_code >= 400:
            try:
                message = self._message(_json(r))
            except (TryLater, AttributeError, KeyError, IndexError, TypeError):
                message = None
            raise Refused((message or f"Refused the request (error {r.status_code})")[:300])
        return _json(r)

    def _message(self, body: dict) -> str | None:
        raise NotImplementedError

    def companies(self, tokens: Tokens, hint: str | None, known: AccountingConnection | None) -> list[Company]:
        raise NotImplementedError

    def options(self, token: str, conn: AccountingConnection) -> dict[str, list[dict]]:
        return {"accounts": [], "taxes": []}

    def check(self, token: str, conn: AccountingConnection) -> Company:
        raise NotImplementedError

    def send(self, job: Job) -> Sent:
        raise NotImplementedError

    def disconnect(self, tokens: Tokens, conn: AccountingConnection) -> None:
        r = _http("POST", URLS[self.name]["revoke"], json={"token": tokens.refresh}, auth=self.credentials)
        if r.status_code >= 400:
            raise Refused(f"Did not confirm (error {r.status_code})")


class QuickBooks(Provider):
    name, label, scope = "quickbooks", "QuickBooks Online", "com.intuit.quickbooks.accounting"

    @property
    def api(self) -> str:
        return URLS[self.name]["sandbox" if get_settings().quickbooks_sandbox else "api"]

    def _message(self, body: dict) -> str | None:
        error = body["Fault"]["Error"][0]
        return error.get("Detail") or error.get("Message")

    def _at(self, realm: str, path: str) -> str:
        return f"{self.api}/v3/company/{quote(realm, safe='')}/{path}"

    def _query(self, token: str, realm: str, entity: str, where: str = "", fields: str = "*") -> list[dict]:
        q = f"select {fields} from {entity}{' where ' + where if where else ''} maxresults 1000"  # noqa: S608 - QuickBooks' query language; values pass through _text
        body = self._call("GET", self._at(realm, "query"), token, params={"query": q, "minorversion": "75"})
        return body.get("QueryResponse", {}).get(entity, [])

    @staticmethod
    def _text(value: str) -> str:
        return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"

    def _company(self, token: str, realm: str) -> Company:
        info = self._query(token, realm, "CompanyInfo")[0]
        money = self._query(token, realm, "Preferences")[0].get("CurrencyPrefs", {})
        return Company(realm, info.get("CompanyName") or f"Company {realm}", {
            "country": info.get("Country") or "US", "currency": money.get("HomeCurrency", {}).get("value"),
            "multicurrency": bool(money.get("MultiCurrencyEnabled"))})

    def companies(self, tokens, hint, known):
        if not hint or not hint.isdigit():
            raise Reconnect
        return [self._company(tokens.access, hint)]

    def check(self, token, conn):
        return self._company(token, conn.external_id)

    def options(self, token, conn):
        accounts = self._query(token, conn.external_id, "Account", "Classification = 'Expense' and Active = true")
        taxes = [] if conn.settings.get("country") == "US" else self._query(token, conn.external_id, "TaxCode", "Active = true")
        return {"accounts": [{"id": a["Id"], "name": a.get("FullyQualifiedName") or a["Name"]} for a in accounts],
                "taxes": [{"id": t["Id"], "name": t["Name"]} for t in taxes]}

    def _create(self, job: Job, path: str, body: dict) -> dict:
        return self._call("POST", self._at(job.conn.external_id, path), job.token, json=body,
                          params={"requestid": job.request_key(body), "minorversion": "75"})

    def _vendor(self, job: Job) -> str:
        name = " ".join(job.doc.vendor_name.replace(":", " ").split())[:100]
        found = self._query(job.token, job.conn.external_id, "Vendor", f"DisplayName = {self._text(name)}")
        if found:
            return found[0]["Id"]
        body = {"DisplayName": name}
        if job.conn.settings.get("multicurrency"):
            body["CurrencyRef"] = {"value": job.doc.currency}
        return self._create(job, "vendor", body)["Vendor"]["Id"]

    def send(self, job):
        doc, settings = job.doc, job.conn.settings
        entity, path = ("VendorCredit", "vendorcredit") if doc.doc_type == "credit_note" else ("Bill", "bill")
        rows, tax, total = _bill(doc)
        if not settings.get("multicurrency") and settings.get("currency") not in (None, doc.currency):
            raise Refused(f"The document is in {doc.currency}, but this company only uses {settings['currency']}")
        vendor = self._vendor(job)

        number_ = (doc.invoice_number or "")[:21]
        issued = doc.issue_date.isoformat() if doc.issue_date else None
        if number_ or issued:
            where = f"DocNumber = {self._text(number_)}" if number_ else f"TxnDate = '{issued}'"
            for other in self._query(job.token, job.conn.external_id, entity, where):
                if str(doc.id) in (other.get("PrivateNote") or ""):
                    return self._sent(other, path, total)
                if number_ and other.get("VendorRef", {}).get("value") == vendor:
                    raise Refused(f"It already has {number_} from {doc.vendor_name.rstrip('.')}. Nothing was added.")

        tax_code = settings.get("tax_id") if tax else None
        if tax and not tax_code:
            rows = [*rows, ("Tax", tax)]
        account = {"AccountRef": {"value": settings["account_id"]}}
        if tax_code:
            account["TaxCodeRef"] = {"value": tax_code}
        body = {"VendorRef": {"value": vendor},
                "PrivateNote": f"{doc.invoice_number or doc.original_filename} from Stratify {_document_link(doc)}",
                "Line": [{"DetailType": "AccountBasedExpenseLineDetail", "Amount": number(a), "Description": d,
                          "AccountBasedExpenseLineDetail": account} for d, a in rows]}
        if number_:
            body["DocNumber"] = number_
        if issued:
            body["TxnDate"] = issued
        if doc.due_date and entity == "Bill":
            body["DueDate"] = doc.due_date.isoformat()
        if settings.get("multicurrency"):
            body["CurrencyRef"] = {"value": doc.currency}
        if settings.get("country") != "US":
            body["GlobalTaxCalculation"] = "TaxExcluded" if tax_code else "NotApplicable"
            if tax_code:
                body["TxnTaxDetail"] = {"TotalTax": number(tax)}
        return self._sent(self._create(job, path, body)[entity], path, total)

    def _sent(self, made: dict, path: str, total: Decimal) -> Sent:
        host = "app.sandbox.qbo.intuit.com" if get_settings().quickbooks_sandbox else "app.qbo.intuit.com"
        return Sent(made["Id"], f"https://{host}/app/{path}?txnId={quote(made['Id'], safe='')}",
                    _total_note(made.get("TotalAmt"), total, self.label))


class Xero(Provider):
    name, label = "xero", "Xero"
    scope = "offline_access accounting.invoices accounting.contacts accounting.settings.read"

    def _message(self, body: dict) -> str | None:
        errors = [e["Message"] for el in body.get("Elements", []) for e in el.get("ValidationErrors", [])]
        return "; ".join(errors) or body.get("Message") or body.get("Detail")

    def _api(self, method: str, path: str, token: str, tenant: str, headers: dict | None = None, **kw) -> dict:
        return self._call(method, f"{self.api}/api.xro/2.0/{path}", token, {"xero-tenant-id": tenant, **(headers or {})}, **kw)

    def _tenants(self, token: str) -> list[dict]:
        return [c for c in self._call("GET", f"{self.api}/connections", token) if c.get("tenantType") == "ORGANISATION"]

    def companies(self, tokens, hint, known):
        found = [Company(c["tenantId"], c.get("tenantName") or "Unnamed organisation") for c in self._tenants(tokens.access)]
        return [c for c in found if known and c.id == known.external_id] or found

    def check(self, token, conn):
        org = self._api("GET", "Organisation", token, conn.external_id)["Organisations"][0]
        return Company(conn.external_id, org["Name"], {"country": org.get("CountryCode"), "currency": org.get("BaseCurrency")})

    def options(self, token, conn):
        accounts = self._api("GET", "Accounts", token, conn.external_id, params={"where": 'Class=="EXPENSE" AND Status=="ACTIVE"'})["Accounts"]
        taxes = self._api("GET", "TaxRates", token, conn.external_id)["TaxRates"]
        return {"accounts": [{"id": a["Code"], "name": f"{a['Code']} {a['Name']}"} for a in accounts if a.get("Code")],
                "taxes": [{"id": t["TaxType"], "name": t["Name"]} for t in taxes
                          if t.get("Status") == "ACTIVE" and t.get("CanApplyToExpenses")]}

    def send(self, job):
        doc, settings, tenant = job.doc, job.conn.settings, job.conn.external_id
        credit = doc.doc_type == "credit_note"
        kind, id_, number_, type_ = (("CreditNotes", "CreditNoteID", "CreditNoteNumber", "ACCPAYCREDIT") if credit
                                     else ("Invoices", "InvoiceID", "InvoiceNumber", "ACCPAY"))
        rows, tax, total = _bill(doc)
        link = _document_link(doc)
        if doc.invoice_number:
            wanted = doc.invoice_number.replace("\\", "").replace('"', "")
            found = self._api("GET", kind, job.token, tenant, params={"where": f'Type=="{type_}" AND {number_}=="{wanted}"'})[kind]
            for other in found:
                if other.get("Status") in ("DELETED", "VOIDED"):
                    continue
                same = (other.get("Contact", {}).get("Name") or "").casefold() == doc.vendor_name.casefold()
                if other.get("Url") == link or (job.maybe_sent and same and _total_note(other.get("Total"), total, "") is None):
                    return self._sent(other, id_, credit, total)
                if same:
                    raise Refused(f"It already has {doc.invoice_number} from {doc.vendor_name.rstrip('.')}. Nothing was added.")

        tax_type = settings.get("tax_id") if tax else None
        if tax and not tax_type:
            rows = [*rows, ("Tax", tax)]
        lines, left, net = [], tax, sum(a for _, a in rows)
        for n, (description, amount) in enumerate(rows, 1):
            line = {"Description": description, "Quantity": 1, "UnitAmount": number(amount), "AccountCode": settings["account_id"]}
            if tax_type:  # the printed tax, shared out in proportion; the last line takes the rounding
                share = left if n == len(rows) or not net else (tax * amount / net).quantize(CENT)
                left -= share
                line |= {"TaxType": tax_type, "TaxAmount": number(share)}
            lines.append(line)
        body = {"Type": type_, "Status": "DRAFT", "Contact": {"Name": doc.vendor_name}, "CurrencyCode": doc.currency,
                "LineAmountTypes": "Exclusive" if tax_type else "NoTax", "LineItems": lines}
        if doc.invoice_number:
            body[number_] = doc.invoice_number
        if doc.issue_date:
            body["Date"] = doc.issue_date.isoformat()
        if doc.due_date and not credit:
            body["DueDate"] = doc.due_date.isoformat()
        if not credit and link.startswith("https://"):
            body["Url"] = link
        made = self._api("PUT", kind, job.token, tenant, {"Idempotency-Key": job.request_key(body)}, json=body, params={"unitdp": "4"})
        return self._sent(made[kind][0], id_, credit, total)

    def _sent(self, made: dict, id_: str, credit: bool, total: Decimal) -> Sent:
        page = "ViewCreditNote.aspx?creditNoteID=" if credit else "View.aspx?InvoiceID="
        return Sent(made[id_], f"https://go.xero.com/AccountsPayable/{page}{quote(made[id_], safe='')}",
                    _total_note(made.get("Total"), total, self.label))

    def disconnect(self, tokens, conn):
        # Revoking the token would also cut off this person's other Xero organisations, so only this one is removed.
        for c in self._tenants(tokens.access):
            if c["tenantId"] == conn.external_id:
                self._call("DELETE", f"{self.api}/connections/{c['id']}", tokens.access)


class GoogleSheets(Provider):
    name, label = "google_sheets", "Google Sheets"
    scope = "https://www.googleapis.com/auth/drive.file"  # only files this app made
    doc_types = ("invoice", "receipt", "purchase_order", "credit_note", "other")
    needs_account = False
    extra = {"access_type": "offline", "prompt": "consent"}
    columns = exports.BASE + exports.TAIL
    tab = "Documents"

    def _message(self, body: dict) -> str | None:
        return body["error"]["message"]

    def _append(self, token: str, sheet: str, row: list) -> None:
        # RAW: nothing from a document is ever run as a formula.
        self._call("POST", f"{self.api}/v4/spreadsheets/{quote(sheet, safe='')}/values/{self.tab}!A1:append", token,
                   params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"}, json={"values": [row]})

    def _sheet(self, token: str, sheet: str) -> Company:
        body = self._call("GET", f"{self.api}/v4/spreadsheets/{quote(sheet, safe='')}", token,
                          params={"fields": "spreadsheetId,properties.title,sheets.properties.title"})
        if self.tab not in [s["properties"]["title"] for s in body.get("sheets", [])]:
            raise Refused(f"The tab named {self.tab} is missing. Rename it back, or connect again for a new spreadsheet.")
        return Company(body["spreadsheetId"], body["properties"]["title"])

    def companies(self, tokens, hint, known):
        if known and known.external_id:
            try:
                return [self._sheet(tokens.access, known.external_id)]
            except Refused:
                pass  # deleted, or another Google account: start a new one
        made = self._call("POST", f"{self.api}/v4/spreadsheets", tokens.access, json={
            "properties": {"title": "Stratify approved documents"},
            "sheets": [{"properties": {"title": self.tab, "gridProperties": {"frozenRowCount": 1}}}]})
        self._append(tokens.access, made["spreadsheetId"], [c.replace("_", " ").capitalize() for c in self.columns])
        return [Company(made["spreadsheetId"], made["properties"]["title"])]

    def check(self, token, conn):
        return self._sheet(token, conn.external_id)

    def send(self, job):
        sheet = job.conn.external_id
        done = Sent(str(job.doc.id), f"https://docs.google.com/spreadsheets/d/{quote(sheet, safe='')}")
        if job.maybe_sent:  # appending twice adds two rows, so look first
            ids = self._call("GET", f"{self.api}/v4/spreadsheets/{quote(sheet, safe='')}/values/{self.tab}!A:A", job.token).get("values", [])
            if [str(job.doc.id)] in ids:
                return done
        record = exports.record(job.doc, [])
        row = [number(Decimal(record[c])) if c in exports.NUMERIC and record[c] else record[c] or "" for c in self.columns]
        self._append(job.token, sheet, row)
        return done


PROVIDERS: dict[str, Provider] = {p.name: p for p in (QuickBooks(), Xero(), GoogleSheets())}


def new_key() -> str:
    return uuid.uuid4().hex
