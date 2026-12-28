# Progress

State on 28 December 2026, branch `release/1.0.0-rc.3`, made from `main` with the finished work. The short commit numbers in these documents, except `e5636259` and `3917d17e`, belong to the local development branch `feat/market-readiness`, which is not published. Tasks: [MARKET_READINESS_ROADMAP.md](MARKET_READINESS_ROADMAP.md).

| Priority | Done | Partly | Blocked by the owner | Not started |
|---|---|---|---|---|
| P0 | 15 | | 5: real documents, Stripe, leaked keys, staging, legal | |
| P1 | 11 | 3: CI, alerts, scans | 1: accounting sandboxes | |
| P2 | 1 | | 1: live AI test | 2: email-in, bank statements |
| P3 | | | | 1: SSO, outside audits |

## History

| Commit | What |
|---|---|
| `7251aa30`, `478d04a4` | Secrets and build output no longer tracked; dependencies locked |
| `083f4c8e` | Schema, sessions, organizations, roles, row security |
| `18081ceb` | Original simulated modules removed |
| `eb200d27` | Reading engine and synthetic documents |
| `1cb9fc07`, `afad688a` | Review, exports, webhooks, billing, metrics, tests |
| `5db563e1`, `9d6ae7bd` | Corrections settle related doubts; seed data and API contract |
| `22fb0fcf` | New web application |
| `686e31cf` | Concurrent page views no longer crash the API |
| `6a2dafb3` | Containers, backup, restore, CI |
| `56fb0c56` | Short invoices on grainy scans are read; overview nine times faster |
| `d86c63eb` | True answers during outages |
| earlier in December | Queue metric, full export, contact notification, first documents |
| `7679bfea` | Leaked credentials traced; secret scanning; the published key is refused |
| `477c8dda` | Two-factor sign-in |
| `11b4545b` | New scan reader, measured on documents made by others; several AI providers with consent and a spending limit |
| `9680e43d` | QuickBooks Online, Xero and Google Sheets connections; no row values in database error logs |
| `5d150f59` | Subscriptions checked with Stripe directly; plans created in Stripe with one command |
| `049beee0` | Operator alerts, status address, server setup, checked backups |
| `4001a85e`, `8ead2178`, `c1379f15`, `19d1a616` | Wrong passes traced; second look at the page, stricter checks; nine new test sets; first-contact results |
| `792b2c3d` | AI asked only when needed, only the agreed model, limit per organization |
| `d520d703` | Ready-made checks for Stripe's test mode and the accounting test companies |
| `c4685bd1` | Hostile inputs, limit on text per page, license position |
| `bebb0b5d` | Release script with automatic rollback, release workflow, object storage tried |
| `aaf4b4c5`, `8f7d70b2` | Value report |
| `3e973871`, `1ef00fc4`, `9826dbc9`, `60796bd8` | Real invoices: causes traced, rules repaired, measured once on 37 real and 68 invented documents nobody had tuned on |
| `5ba1375d` | Uploaded PDFs open in a separate, limited process; reading methods compared |
| `55d0c849` | Checks and guide for every outside service, pilot plan, release notes |
| `b0c5027c` | Guided setup, pilot measurement, Stripe test in containers, reporting to Microsoft switched off |

## Picking this up

1. `make up`, `make seed`, then read [TECHNICAL_ARCHITECTURE.md](TECHNICAL_ARCHITECTURE.md).
2. Extraction rules: `backend/app/extraction/rules.py`. Change nothing there without `python -m evals.benchmark`; after tuning, quote only figures from a seed you have not looked at.
3. New table with `org_id`: add row security in its migration, or a test fails.
4. After an API change: `make types`.
5. The next accuracy test needs new documents: every set has been scored once. Use `make pilot`.
6. **Nothing that blocks the pilot can be done without the owner.** Bank statements (STRAT-033) and email-in (STRAT-032) should wait until a pilot shows that anyone wants them.
