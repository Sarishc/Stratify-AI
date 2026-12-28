# Product requirements

## Who and why

**First customer:** a bookkeeping or accounting firm, or a small finance team, typing 100 to 5,000 supplier invoices a month into other software. They lose time to typing, and more to finding the entry that was typed wrong.

**Promise:** stop retyping, and know which documents deserve a second look.

**Principle:** a wrong value that looks right is worse than a question. The product never fills a gap with a guess.

## State of each requirement

Working = verified by an automated test in this repository. "Tests" names where.

| Area | Requirement | State | Tests |
|---|---|---|---|
| Accounts | Register, confirm email, sign in, reset, sessions, two-factor sign-in, delete account | Working | `test_accounts`, `test_two_factor`, `journey.spec`, `two-factor.spec` |
| Teams | Organizations, invitations, owner/administrator/reviewer/viewer | Working | `test_organizations`, `journey.spec` |
| Isolation | Application checks plus database row security | Working | `test_tenant_isolation` |
| Upload | Drag, several files, type/size/page checks, exact duplicates, clear reasons | Working | `test_documents`, `failures.spec` |
| Upload | Newer version of the same file | Not built. A changed file is a new document, held as a possible duplicate if vendor and number match | |
| Reading | Invoices, receipts, purchase orders, credit notes | Typed documents well, photographed receipts poorly; **unproven on customers' own** ([EVALUATION.md](EVALUATION.md)) | `test_accuracy_gate` |
| Reading | Statements and reports | Recognized and stored only | `test_bank_statement_is_recognized_but_not_guessed_at` |
| Reading | Spreadsheets | Working for a simple invoice layout | `test_spreadsheets` |
| Reading | Custom fields per organization | Working | `test_custom_field_…` |
| Reading | AI second reading | Built, tested with a replaced network call, **never run live** | `test_extraction` |
| Review | Source highlight, confidence, corrections, history, comments, assignment, approve/reject | Working | `journey.spec`, `quality.spec` |
| Records | Search, filter, sort, pages, vendors, per-currency totals | Working | `test_insights`, `test_documents` |
| Metrics | Measured from records; time saved is labelled an estimate and its assumption can be changed | Working | `test_metrics_are_measured_from_real_records` |
| Export | CSV, Excel, JSON, REST API, signed webhooks | Working. Webhooks tested against a local receiver | `test_webhooks`, `test_exports_…` |
| Export | QuickBooks Online, Xero, Google Sheets | Built, tested against stand-ins, **never tried with the real services**, hidden until configured | `test_accounting` |
| Export | Data warehouses | Not built; use the API or files | |
| Questions | Fixed grammar over approved records, with sources; no generated SQL | Working | `test_insights` |
| Billing | Plans, limits, trial, upgrade, downgrade, cancel, failed payment | Working with locally signed events, and requests checked by Stripe's mock server; **no real Stripe checkout yet** | `test_billing`, `journey.spec` |
| Privacy | Retention period, deletion, audit log, off-by-default AI | Working | `test_retention`, `test_delete_…` |
| Privacy | One download with everything an organization holds | Working | `test_owner_can_download_everything`, `journey.spec` |
| Help | 9 articles, contact form | Working | `quality.spec` |

## Limits a customer meets

20 MB and 50 pages per file, 20 files per upload, 120 API requests a minute per key, webhook retries after 1, 5 and 30 minutes, 2 and 12 hours. Email links last 24 hours (confirm), 1 hour (reset), 7 days (invite).

## Not planned before the pilot

Paying suppliers, approval chains, mobile apps, single sign-on, model training on customer data.
