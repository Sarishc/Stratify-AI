# Testing

## What runs

| Suite | Content | Result, 28 December 2026 |
|---|---|---|
| Backend, `pytest` | 357 cases against real PostgreSQL and Redis. Stripe, the AI providers, the accounting services and outside webhook receivers are replaced | All pass; 89% line and branch coverage |
| Frontend, `vitest` | 27 cases: formatting, the review form and its timer, accounting connections | All pass |
| Browser, `playwright` | 18 journeys against the running containers with real email, worker and extraction | All pass in 60 s |
| Accuracy gate | Part of `pytest`: fails below 0.99/0.98 precision/recall (digital), 0.97/0.95 (scanned) | Passes |
| Stripe's requests | One `pytest` case sends each kind of request to Stripe's own mock server, which refuses unknown or malformed parameters. Set `STRIPE_MOCK_URL` | Passes |
| Restore | `scripts/test-restore.sh`: back up, restore into an empty installation, compare counts, open every document | 136 documents, 0 unusable, 13 s |
| Static | Ruff, ESLint, TypeScript, actionlint, shellcheck, migration drift, pip-audit, npm audit | Clean, except the Pillow advisory |

CI runs on GitHub for every pull request. All five jobs passed at the [first run](https://github.com/Sarishc/Stratify-AI/actions/runs/52401137072), 28 December 2026.

One full browser run failed 5 of 17 on time limits while the test machine was overloaded (a page that normally takes under 2 s took 38 s). The same build passed 17 of 17 immediately afterwards.

Least covered: `workers/tasks.py` 51% and `services/email.py` 50% (exercised by the browser tests instead, which coverage does not count), `extraction/ai.py` 77%.

## Extraction accuracy

Figures, sources, licenses and limits are in [EVALUATION.md](EVALUATION.md). In short: 1,000 of 1,000 key values right on 200 new, ordinary digital invoices; 92.6% on 37 new real ones; 63 to 91% at first contact with others; photographed receipts always go to a person.

**Before a pilot:** at least 100 real documents with consent, against the pass marks in [PILOT_PLAN.md](../launch/PILOT_PLAN.md).

## Speed

Apple laptop, Docker with 8 cores and 4 GB, client on the same machine, rate limits off. Not a promise for a server.

| Measurement | Result |
|---|---|
| 96 documents (80 digital, 16 scanned) uploaded at once, 2 reading processes | Read in 47 s, 123 a minute, none failed |
| Reading one document, idle machine | 0.2 s digital; 2 s per scanned page, using 4 processor-seconds |
| 25 people clicking without pause | 205 requests/s, no errors, 95% under 250 ms |
| Organization with 50,000 documents: list, search, vendors | 10 to 134 ms |
| Same, overview page | 138 ms (1,262 ms before its query was rewritten) |
| Memory of the reading worker, at most | 1.41 GB with two scans at once |
| Database stopped, worker killed | `/api/v1/status` says 503 at once for the database, after about 3 minutes for the worker, and 200 again after both return |
| Back to the previous version | 18 s by hand; 1 min 50 s when a broken release is noticed by itself; same data |
| Backup of 136 documents restored | 13 s, counts equal, every file opens |

`python -m evals.load http://localhost:3000 http://localhost:8025` (needs `RATE_LIMIT_ENABLED=false`).

Not measured: many organizations at once, hours of continuous load, a real server.

## Tests that need something from outside

| Command in `backend/` | Needs |
|---|---|
| `STRIPE_MOCK_URL=http://127.0.0.1:12111 pytest tests/test_billing.py` | `docker run -p 12111:12111 stripe/stripe-mock` |
| `pytest tests/live/test_object_storage.py` | An S3 server; settings at the top of the file |
| `scripts/test-in-docker.sh tests/live/test_stripe_sandbox.py` | A Stripe test key ([STRIPE_SETUP.md](../launch/STRIPE_SETUP.md)) |
| `python -m app.accounting_check` | A test company ([INTEGRATIONS.md](../launch/INTEGRATIONS.md)) |
| `python -m evals.ai_compare` | A key, and a sum you name ([AI_EVALUATION.md](AI_EVALUATION.md)) |

## Running tests outside containers

Python 3.13, PostgreSQL 16 and Redis. Create roles as in `.github/workflows/ci.yml`, set the four `TEST_…` variables it lists, then `pip install -r requirements-dev.txt && pytest -n 4`. Every worker makes its own database.

Browser tests need `RATE_LIMIT_ENABLED=false`, `STRIPE_WEBHOOK_SECRET` and the two price ids from the CI file in `.env`, and `E2E_STRIPE_WEBHOOK_SECRET`, `BASE_URL`, `MAIL_URL` in the environment.

## Not tested

Real Stripe checkout and portal, the live AI provider, QuickBooks, Xero and Google, a real S3 provider (a stand-in passes), webhooks across the internet, real email delivery, Safari and Firefox, screen readers used by a person, an upgrade with data between two released versions.
