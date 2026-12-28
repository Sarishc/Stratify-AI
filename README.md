# Stratify AI

Turns invoices, receipts and purchase orders into checked, approved records. Each value shows where it came from on the page, amounts are recalculated, and anything doubtful goes to a person before it is exported.

**Status:** works end to end on one machine. Not deployed, and not yet proven on real customer documents or a live Stripe account. See the [readiness assessment](docs/market-readiness/READINESS_ASSESSMENT.md).

## Start it

You need Docker, `make` and `openssl`.

```bash
make up      # creates .env with random secrets, builds, starts, waits until healthy
make seed    # optional: a demo organization with 28 invented documents (prints a password)
make launch  # what the owner still has to do before the first customer, step by step
```

- Application: http://localhost:3000
- Emails it sends, caught locally: http://localhost:8025

Port taken? `WEB_PORT=3200 make up`, and set `APP_URL` in `.env` to match. `make down` stops everything and keeps the data.

## What it does

| | |
|---|---|
| Upload | PDF, JPG, PNG, CSV, XLSX. Type checked by content, 20 MB, 50 pages, duplicates found |
| Read | Embedded PDF text or text recognition for scans, then rules. No data leaves the installation |
| Check | Totals recalculated in decimals, missing and doubtful values flagged, possible duplicate invoices held |
| Review | Page beside values, highlighted source, corrections with history, comments, assignment |
| Use | Search, vendors, CSV/Excel/JSON, REST API, signed webhooks, QuickBooks Online, Xero, Google Sheets, plain questions over approved records |
| Judge | A value report: measured accuracy and checking time, estimated savings |
| Run | Organizations, four roles, two-factor sign-in, row-level tenant isolation, audit log, retention, Stripe plans |

Bank statements and financial reports are recognized and stored, but **not** extracted. The accounting connections were tested only against local stand-ins, never the real services, and stay hidden until you register an app with each provider: [INTEGRATIONS.md](docs/launch/INTEGRATIONS.md).

An optional second reading by an outside AI is off by default: Claude, or any service or local model with an OpenAI-style address. It needs `AI_ENABLED=true` and a key in `.env`, **and** each organization's own opt-in. The default model, Claude Opus 5.6, needs 30-day data retention at Anthropic. It has not been tested against the live service.
To try the same key setup from a developer's machine: `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart` (the containers themselves read only `ANTHROPIC_API_KEY`).

## Work on it

```
backend/    FastAPI, Celery, PostgreSQL, Redis     app/extraction is the reading engine; evals/ measures it
frontend/   Next.js, React, Tailwind               e2e/ holds the browser tests
deploy/     Caddy, production overrides            scripts/ setup, backup, restore
docs/       api/openapi.json, market-readiness/, launch/
```

`make test`, `make e2e`, `make lint`, `make types`. Setup for running tests outside containers is in [TESTING_STRATEGY.md](docs/market-readiness/TESTING_STRATEGY.md).

API reference: [docs/api/openapi.json](docs/api/openapi.json); in development also at `/api/docs`.

## Documents

[Audit of the original code](docs/market-readiness/CURRENT_STATE_AUDIT.md) ·
[Requirements](docs/market-readiness/PRODUCT_REQUIREMENTS.md) ·
[Architecture](docs/market-readiness/TECHNICAL_ARCHITECTURE.md) ·
[Reading accuracy](docs/market-readiness/EVALUATION.md) ·
[Security](docs/market-readiness/SECURITY_AUDIT.md) ·
[Deployment and rollback](docs/market-readiness/DEPLOYMENT_PLAN.md) ·
[Roadmap](docs/market-readiness/MARKET_READINESS_ROADMAP.md) ·
[Risks](docs/market-readiness/RISKS_AND_BLOCKERS.md) ·
[What the owner has to do](docs/market-readiness/OWNER_ACTIONS.md) ·
[Readiness](docs/market-readiness/READINESS_ASSESSMENT.md) ·
[Release and known limits](docs/launch/RELEASE_CANDIDATE.md) ·
[Outside services](docs/launch/SERVICES.md) ·
[Pilot plan](docs/launch/PILOT_PLAN.md) ·
[Launch material](docs/launch/)

All rights reserved. No license is granted; see [LICENSING.md](docs/market-readiness/LICENSING.md) for the position and the decision that is open.
