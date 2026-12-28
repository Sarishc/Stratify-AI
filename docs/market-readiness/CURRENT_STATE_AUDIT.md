# Audit of the original code

What was in the repository at commit `7251aa30`'s parent, before this work. Every statement was checked by running the code or reading the named file, not taken from the README. Paths refer to that version (`git show main:<path>`).

## Result in one paragraph

The original could not process a document. The backend did not install or start, the tables it needed were never created, extraction always returned nothing or a fixed fake answer, and the website never called the backend. It also exposed contact requests to anyone and accepted login tokens signed with a secret published in the code.

## Does it run?

| Step | Result |
|---|---|
| `pip install -r requirements.txt` | Fails: versions conflict |
| Import the backend | Fails: `No module named 'supabase'` |
| Start the API | Fails. With the missing pieces bypassed: login returns 500 and every upload returns 500 |
| Worker (`celery -A main.celery`) | Fails: `main` has no `celery`. Its image also lacked Tesseract |
| `npm ci` | Fails: lock file out of step. Builds only after `npm install` |
| `npm audit` | 23 advisories: 2 critical, 16 high, 5 moderate |
| Tests, CI, migrations | None existed |

## Features

| Feature | State | Evidence |
|---|---|---|
| Upload | Broken | `backend/routers/upload.py`: trusts the client's type, no size limit, always 500 |
| Reading documents | Broken | `ingestion_service.extract_financial_data` always empty; confidences fixed at .8/.7/.9; failures marked "processed" |
| Alternative extraction | Mocked | `extraction_service.py` always returns "ABC Company, 1234.56, INV-001" |
| Questions in plain language | Mocked | `sql_agent.py`, `qa_agent.py`, `ml/vectorstore.py` |
| Warehouse export (Snowflake, BigQuery, Redshift, S3) | Mocked, broken | `etl/etl_runner.py` exports ten "Mock …" rows; connectors use an undefined `datetime` and build SQL from strings |
| Login | Broken | No password column; `jwt.JWTError` does not exist |
| Organizations, roles, invitations | Missing | No such tables |
| Auth, analytics, chat, documents, ETL, extract, templates routes | Broken | `backend/main.py` never mounts them, and they cannot be imported |
| Database | Broken | Three separate `Base` classes, so no table is created |
| Billing | Mocked | `billing_service.py`: invented price ids, webhook only writes a log line, accepts the caller's customer id, no plan limits |
| Contact form | Works, unsafe | `routers/contact.py`: anyone can list and change requests |
| Redaction | Harmful | `utils/redactor.py` stores the originals it redacts |
| Rate limiting | Simulated | Always allows |
| Dashboard | Simulated | `frontend/app/dashboard`: fixed numbers ("1,247", "94.2%"), no API calls anywhere |
| Landing, pricing, features pages | Partly | Render, but about 40 links, most to pages that did not exist |
| Terraform on AWS | Missing | Claimed in the README; no file |

## False public claims (removed)

- "SOC 2 Type II compliance" and GDPR compliance: `app/features/page.tsx:79,83`
- "99.2% accuracy": `Hero.tsx:95`, `FeaturesAccordion.tsx:54,239`
- Invented customer testimonials: `components/landing/testimonials.tsx`
- MIT license: README only, no license file

## Repository

258 tracked files, mostly `.next` build output. The repository is public, and commit `e5636259` contains `frontend/.env` with a realistic JWT secret and encryption key. **Treat both as compromised.** Nothing in the new code uses them. They remain in public history until the owner approves rewriting it.

## What was kept

The choice of technology (FastAPI, PostgreSQL, Redis, Celery, Next.js, Tailwind, Stripe, Tesseract, Docker Compose) and the product idea. The modules above were replaced after checking that no working feature depended on them. They remain in Git history.

## Commercial state

No customers, pricing evidence, or cost data were found in the repository. See [MARKET_ANALYSIS.md](MARKET_ANALYSIS.md).
