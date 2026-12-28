# Architecture

```
browser ─ HTTPS ─ Caddy ─┬─ /api/*  → API (FastAPI) ──┬─ PostgreSQL 16  (records, row-level security)
                         └─ else    → web (Next.js)   ├─ Redis          (job queue, rate limits)
                                                      └─ storage        (encrypted files: volume or S3)
        scheduler (Celery beat) → Redis → worker (Celery: reading, OCR, email, webhooks, accounting) ─ same database and storage
```

One virtual machine runs all of it. The measured capacity ([TESTING_STRATEGY.md](TESTING_STRATEGY.md)) is far beyond a pilot, and one machine is cheap and simple to restore. The API, worker and web parts hold no state, so they can move to separate machines once storage is S3.

## A document's path

1. `services/intake.py`: detect the type from content, check size and pages, fingerprint, lock the organization to make duplicate and quota checks exact, encrypt, store, record.
2. `workers/tasks.py`: only ids travel through the queue. One worker can claim a document; a second delivery does nothing.
3. `extraction/reader.py`: words with positions, from the PDF's text, or from RapidOCR, whose models are part of the installation.
4. `extraction/rules.py`, `parse.py`: classify and extract fields and lines, each with its page and box.
5. `extraction/ai.py` (off by default): a second reading by the providers in `AI_PROVIDERS`, tried in order (`providers.py`: Anthropic, or any service or local model with an OpenAI-style address). A value is discarded unless it occurs on the cited line. Disagreement goes to a person.
6. `extraction/validate.py`: required fields, arithmetic in `Decimal`, date order, tax sense, duplicates by vendor and number.
7. Status is `ready` only if everything is present, confident and consistent, otherwise `needs_review`. A person approves either way.
8. `services/exports.py`, `webhooks.py`, `accounting.py`: approved records leave.

`services/ledgers.py` speaks to QuickBooks Online, Xero and Google Sheets; `services/accounting.py` holds what they share: permissions, the queue, retries and the log. Subscriptions are a copy of Stripe's (`services/billing.py`). `services/watch.py` tells the operator when something is wrong.

States: `queued → processing → needs_review | ready → approved | rejected`, or `failed` with a reason. Edits carry a version number; a stale one is refused.

## Decisions

| Decision | Reason | Cost |
|---|---|---|
| Rules first, AI optional | Documents stay on the installation, results are repeatable, cost is near zero | Unusual layouts need review |
| Tenant isolation in the application **and** PostgreSQL row security | A forgotten filter returns nothing instead of another customer's data | Every session sets its tenant; the app uses a role that owns nothing |
| Server-side sessions in an HttpOnly cookie | Can be ended at once | One lookup per request |
| Questions use a fixed grammar | No generated SQL, exact sums, always sourced | Understands fewer phrasings and says so |
| Page pictures drawn on the server, cached encrypted | Active content never reaches the browser; PDFium crashes if two threads enter it, so drawing is serialized | Storage for one picture per opened page |
| Only unpaid bills or drafts are sent to accounting | A mistake can be corrected there, and no money moves | Receipts and purchase orders are left out |

## When something breaks

| Failure | Behaviour | Checked by |
|---|---|---|
| Worker killed while reading | Waiting jobs continue; the interrupted ones restart after 20 to 30 minutes, at most 3 attempts | Killed the container with 14 of 16 scans unfinished: none lost. 14 done within 24 s, the last 2 after 11 min |
| Redis stops | Upload is saved and queued up to 15 minutes later. With rate limits on, sign-in and uploads answer 503 | Container stopped; `test_redis_outage_closes_the_door` |
| Database stops | 503, serving again 0.6 s after it returns | Container stopped |
| Same job twice, or deleted while reading | No double effect | `test_documents` |
| Accounting service down | Tried again after 1, 5 and 30 minutes, 2 and 12 hours; looked for before it is sent again | `test_accounting` |
| Stripe's message lost | Asked for after checkout and every 6 hours | `test_a_lost_message_is_corrected` |
| AI provider down | Rules' result is used and the document says so | `test_outage_falls_back_and_says_so` |

## Data

24 tables, five migrations. Every table with an `org_id` has row security, enforced by `test_every_table_with_an_organization_is_protected`, which fails when a new table forgets it. Money is `NUMERIC` with its currency; totals in different currencies are never added.

API contract: [openapi.json](../api/openapi.json). The website's types are generated from it, and CI fails if either is out of date.
