# Roadmap

P0 blocks a paid pilot. P1 is needed to sell well. P2 sets the product apart. P3 is for large customers.

**Done** means built, tested and checked in the running product on one machine, not on a server.

| ID | Task | Priority | Status |
|---|---|---|---|
| [STRAT-001](#strat-001) | Install, start and one-command setup | P0 | Done |
| [STRAT-002](#strat-002) | Remove false claims and simulated features | P0 | Done |
| [STRAT-003](#strat-003) | Accounts and sessions | P0 | Done |
| [STRAT-004](#strat-004) | Organizations, roles, invitations | P0 | Done |
| [STRAT-005](#strat-005) | Tenant isolation in application and database | P0 | Done |
| [STRAT-006](#strat-006) | Safe upload and encrypted storage | P0 | Done |
| [STRAT-007](#strat-007) | Reading engine with evidence and checks | P0 | Done |
| [STRAT-008](#strat-008) | Prove accuracy on real documents | P0 | Blocked |
| [STRAT-009](#strat-009) | Review workspace | P0 | Done |
| [STRAT-010](#strat-010) | Reliable background work | P0 | Done |
| [STRAT-011](#strat-011) | Behaviour during outages | P1 | Done |
| [STRAT-012](#strat-012) | Exports, API, signed webhooks | P1 | Done |
| [STRAT-013](#strat-013) | Search, vendors, measured metrics | P1 | Done |
| [STRAT-014](#strat-014) | Questions over approved records | P2 | Done |
| [STRAT-015](#strat-015) | Plans, limits and payment events | P0 | Done |
| [STRAT-016](#strat-016) | Real Stripe test-mode checkout | P0 | Blocked |
| [STRAT-017](#strat-017) | Website, help, accessibility | P1 | Done |
| [STRAT-018](#strat-018) | Security controls and review | P0 | Done |
| [STRAT-019](#strat-019) | Leaked keys in public history | P0 | Done |
| [STRAT-020](#strat-020) | Backup, restore, rollback | P0 | Done |
| [STRAT-021](#strat-021) | Continuous integration | P1 | Partly done |
| [STRAT-022](#strat-022) | Speed and load | P1 | Done |
| [STRAT-023](#strat-023) | Staging installation | P0 | Blocked |
| [STRAT-024](#strat-024) | Error alerts, off-machine logs, uptime check | P1 | Partly done |
| [STRAT-025](#strat-025) | Legal review of terms and privacy | P0 | Blocked |
| [STRAT-026](#strat-026) | Notify about contact requests | P1 | Done |
| [STRAT-027](#strat-027) | Read scans better | P1 | Partly done |
| [STRAT-028](#strat-028) | Test the AI reader live | P2 | Blocked |
| [STRAT-029](#strat-029) | Accounting connections | P1 | Blocked |
| [STRAT-030](#strat-030) | Download of everything an organization holds | P1 | Done |
| [STRAT-031](#strat-031) | Two-factor sign-in | P1 | Done |
| [STRAT-032](#strat-032) | Email a document in | P2 | Not started |
| [STRAT-033](#strat-033) | Bank statements | P2 | Not started |
| [STRAT-034](#strat-034) | Single sign-on, independent penetration test, SOC 2 | P3 | Not started |
| [STRAT-035](#strat-035) | Stop wrong values from passing as ready | P0 | Done |
| [STRAT-036](#strat-036) | Value report | P1 | Done |
| [STRAT-037](#strat-037) | Release that goes back by itself | P1 | Done |
| [STRAT-038](#strat-038) | Hostile documents and requests | P0 | Done |
| [STRAT-039](#strat-039) | Read real invoices with unusual layouts better | P0 | Done |
| [STRAT-040](#strat-040) | Pilot package | P1 | Done |
| [STRAT-041](#strat-041) | Guided setup and pilot measurement | P1 | Done |

## STRAT-001

**Install, start and one-command setup** · P0 · Done

- **Why:** Nobody can build, test or sell what does not start.
- **Depends on:** nothing
- **Build:** Compose file, generated secrets, migrations before start, health checks, seed data.
- **Accepted when:** `make up` ends healthy on a clean checkout.
- **Tests:** Browser suite against the containers
- **Evidence:** `6a2dafb3`; 3.5 min first build, all services healthy

## STRAT-002

**Remove false claims and simulated features** · P0 · Done

- **Why:** False compliance and accuracy claims are a legal risk and end trust.
- **Depends on:** nothing
- **Build:** Delete invented testimonials, fixed numbers, mock extraction, dead links.
- **Accepted when:** No fixed business number; no link without a page.
- **Tests:** `quality.spec` (dead links)
- **Evidence:** `18081ceb`, `22fb0fcf`

## STRAT-003

**Accounts and sessions** · P0 · Done

- **Why:** The original could not log anyone in.
- **Depends on:** STRAT-001
- **Build:** Register, confirm, sign in and out, reset, change, delete; hashed tokens; limits.
- **Accepted when:** No account enumeration; reset ends sessions.
- **Tests:** `test_accounts` (12), `journey.spec`
- **Evidence:** `083f4c8e`

## STRAT-004

**Organizations, roles, invitations** · P0 · Done

- **Why:** Customers are teams.
- **Depends on:** STRAT-003
- **Build:** Four roles, seat limits, last owner protected.
- **Accepted when:** No role can raise itself.
- **Tests:** `test_organizations` (9), `journey.spec`
- **Evidence:** `083f4c8e`

## STRAT-005

**Tenant isolation in application and database** · P0 · Done

- **Why:** One leak of financial data ends the company.
- **Depends on:** STRAT-004
- **Build:** Filter in code, PostgreSQL row security, separate role.
- **Accepted when:** Every object route refuses another tenant; a new table without protection fails a test.
- **Tests:** `test_tenant_isolation` (9)
- **Evidence:** `083f4c8e`, `afad688a`

## STRAT-006

**Safe upload and encrypted storage** · P0 · Done

- **Why:** Files come from strangers and hold bank details.
- **Depends on:** STRAT-005
- **Build:** Content type, limits, duplicates, encryption, exact quota.
- **Accepted when:** Hostile and damaged files refused with a reason.
- **Tests:** `test_documents`, `failures.spec`
- **Evidence:** `1cb9fc07`

## STRAT-007

**Reading engine with evidence and checks** · P0 · Done

- **Why:** This is the product.
- **Depends on:** STRAT-006
- **Build:** Text and OCR, fields with source and confidence, decimal arithmetic, no invented values.
- **Accepted when:** Accuracy gate; none passed as ready with a wrong required value.
- **Tests:** `test_extraction`, `evals/`
- **Evidence:** `eb200d27`, `56fb0c56`; synthetic documents only

## STRAT-008

**Prove accuracy on real documents** · P0 · Blocked

- **Why:** Synthetic results say little about a customer's invoices.
- **Depends on:** STRAT-007
- **Build:** 100 or more consented documents, labelled; run the benchmark on them.
- **Accepted when:** No wrong required value passed as ready; amounts 98% right on digital; under 40% of digital sent to review.
- **Tests:** `evals/benchmark.py` with a real set
- **Evidence:** Measured on documents made by others (EVALUATION.md): 1,000 of 1,000 key values on 200 new digital invoices, 92.6% on 37 new real ones, all sent to a person. Needs documents from the owner or a pilot firm

## STRAT-009

**Review workspace** · P0 · Done

- **Why:** Doubtful values need a person.
- **Depends on:** STRAT-007
- **Build:** Page beside values, highlight, edit, history, comments, assign, approve, reject.
- **Accepted when:** Works with keyboard only; two editors cannot overwrite each other.
- **Tests:** `journey.spec`, `failures.spec`, `quality.spec`
- **Evidence:** `22fb0fcf`

## STRAT-010

**Reliable background work** · P0 · Done

- **Why:** A lost document is lost trust.
- **Depends on:** STRAT-006
- **Build:** Claim once, retry, recover, idempotent.
- **Accepted when:** Killing the worker loses nothing.
- **Tests:** `test_documents`; container killed by hand
- **Evidence:** 16 of 16 scans finished

## STRAT-011

**Behaviour during outages** · P1 · Done

- **Why:** Customers must get a true answer.
- **Depends on:** STRAT-010
- **Build:** 503 on outage; saved uploads accepted and queued later.
- **Accepted when:** No saved upload is reported as failed.
- **Tests:** `test_an_upload_is_accepted_when_only_the_queue_is_down`
- **Evidence:** `d86c63eb`

## STRAT-012

**Exports, API, signed webhooks** · P1 · Done

- **Why:** Without a way out there is no value.
- **Depends on:** STRAT-009
- **Build:** CSV, Excel, JSON, keys, signatures, retries, internal addresses blocked.
- **Accepted when:** Export equals the approved record.
- **Tests:** `test_webhooks`, `test_documents`, `test_platform`
- **Evidence:** `1cb9fc07`

## STRAT-013

**Search, vendors, measured metrics** · P1 · Done

- **Why:** Records are only useful if found.
- **Depends on:** STRAT-009
- **Build:** Search, filters, per-currency totals, estimates labelled.
- **Accepted when:** Figures equal hand-counted records.
- **Tests:** `test_insights`
- **Evidence:** `1cb9fc07`, `56fb0c56`

## STRAT-014

**Questions over approved records** · P2 · Done

- **Why:** Quick answers without a report.
- **Depends on:** STRAT-013
- **Build:** Fixed grammar, no generated SQL, sources.
- **Accepted when:** Answers equal the records; unknown questions say so.
- **Tests:** `test_insights`
- **Evidence:** `1cb9fc07`

## STRAT-015

**Plans, limits and payment events** · P0 · Done

- **Why:** Revenue, and cost control.
- **Depends on:** STRAT-004
- **Build:** Checkout, portal, signed events, limits, trial.
- **Accepted when:** Forged, late and repeated events change nothing.
- **Tests:** `test_billing` (10), `journey.spec`
- **Evidence:** `1cb9fc07`; Stripe replaced in tests

## STRAT-016

**Real Stripe test-mode checkout** · P0 · Blocked

- **Why:** Paying has never been tried against Stripe.
- **Depends on:** STRAT-015
- **Build:** Test keys, 6 prices, webhook; pay, fail, upgrade, cancel.
- **Accepted when:** Each step changes the plan correctly.
- **Tests:** By hand with Stripe test cards, then a recorded check
- **Evidence:** `5d150f59`: every request accepted by Stripe's own mock server; one command makes products, prices and portal; lost messages corrected. `d520d703`: the whole journey, with renewals and declined cards, runs with one command. Needs the owner's test keys

## STRAT-017

**Website, help, accessibility** · P1 · Done

- **Why:** First impression and self-service.
- **Depends on:** STRAT-002
- **Build:** Own identity, phone layout, WCAG A/AA rules, 8 articles.
- **Accepted when:** No automated accessibility violation, wide and phone.
- **Tests:** `quality.spec`
- **Evidence:** `22fb0fcf`

## STRAT-018

**Security controls and review** · P0 · Done

- **Why:** Financial data.
- **Depends on:** STRAT-005
- **Build:** See SECURITY_AUDIT.md.
- **Accepted when:** No open high finding in the code.
- **Tests:** `test_platform`, `failures.spec`, audits in CI
- **Evidence:** Self-reviewed only. Fourth review: Pillow fault out of reach, logs clean, key rotation rehearsed

## STRAT-019

**Leaked keys in public history** · P0 · Done

- **Why:** Anyone can read them.
- **Depends on:** nothing
- **Build:** Replace wherever used; decide on rewriting history.
- **Accepted when:** Owner confirms.
- **Tests:** None
- **Evidence:** The owner confirmed on 28 December 2026: local development values, never deployed, not reused. The new version refuses the published key; new commits are scanned

## STRAT-020

**Backup, restore, rollback** · P0 · Done

- **Why:** Recovery that was never tried does not exist.
- **Depends on:** STRAT-001
- **Build:** Encrypted backup, restore into empty, rehearsal script.
- **Accepted when:** Counts equal and every file opens.
- **Tests:** `scripts/test-restore.sh`
- **Evidence:** `049beee0`: each backup is read back, copied elsewhere and pruned. 216 documents restored in 13 s; rollback 18 s

## STRAT-021

**Continuous integration** · P1 · Partly done

- **Why:** Keeps all of this true.
- **Depends on:** STRAT-001
- **Build:** Tests, accuracy, journeys, restore, audits.
- **Accepted when:** Green on GitHub.
- **Tests:** The workflow
- **Evidence:** Workflows, the release script included, pass actionlint and shellcheck. Never run on GitHub: nothing pushed

## STRAT-022

**Speed and load** · P1 · Done

- **Why:** No claims without measurements.
- **Depends on:** STRAT-010
- **Build:** Load tool, large tenant, fix what is slow.
- **Accepted when:** 95% under 500 ms with 25 people; none failed.
- **Tests:** `evals/load.py`
- **Evidence:** `686e31cf`, `56fb0c56`; remeasured with the new reader; laptop only

## STRAT-023

**Staging installation** · P0 · Blocked

- **Why:** Production settings are untested on a server.
- **Depends on:** STRAT-020, STRAT-021
- **Build:** Machine, domain, email provider, HTTPS; run journeys and restore there.
- **Accepted when:** Journeys pass over HTTPS.
- **Tests:** Browser suite with `BASE_URL`
- **Evidence:** `049beee0`: `scripts/setup.sh staging <domain>` writes the settings, and they were checked. `bebb0b5d`: release with automatic rollback and object storage rehearsed locally. Needs approval to spend

## STRAT-024

**Error alerts, off-machine logs, uptime check** · P1 · Partly done

- **Why:** We must know before the customer does.
- **Depends on:** STRAT-023
- **Build:** Email to the operator; a status address for an outside monitor; ship logs elsewhere.
- **Accepted when:** A provoked error alerts within 5 minutes.
- **Tests:** `test_platform`; provoked in the running containers
- **Evidence:** `049beee0`: alert received for waiting work, errors, disk, missing backup. An outside monitor and off-machine logs need an account

## STRAT-025

**Legal review of terms and privacy** · P0 · Blocked

- **Why:** Registration asks people to accept them, and both are marked draft.
- **Depends on:** nothing
- **Build:** Lawyer; processor agreement; sub-processor list.
- **Accepted when:** Draft mark removed after approval.
- **Tests:** None
- **Evidence:** Drafts at `/terms` and `/privacy`

## STRAT-026

**Notify about contact requests** · P1 · Done

- **Why:** A lost enquiry is a lost customer.
- **Depends on:** nothing
- **Build:** Email the operator, or publish an address.
- **Accepted when:** A message arrives.
- **Tests:** `test_platform`
- **Evidence:** Set `CONTACT_EMAIL`

## STRAT-027

**Read scans better** · P1 · Partly done

- **Why:** Most scans were sent to a person.
- **Depends on:** STRAT-008
- **Build:** New reader, checked against documents made by others.
- **Accepted when:** Under 40% of scans to review with no wrong value passed.
- **Tests:** `evals/benchmark.py`, `evals/external.py`
- **Evidence:** `11b4545b`, `4001a85e`. Simulated scans: 99 to 100% of key values, 90 to 93% still go to a person. Photographed receipts all do, by rule

## STRAT-028

**Test the AI reader live** · P2 · Blocked

- **Why:** May help with odd layouts.
- **Depends on:** STRAT-008
- **Build:** Key and budget; measure accuracy and cost on the same set.
- **Accepted when:** Better first-contact accuracy, cost under $0.05.
- **Tests:** `evals/benchmark.py`
- **Evidence:** `11b4545b`: several providers, monthly spending limit, named consent, tested with replaced calls. `792b2c3d`: one named model, no silent fallback, limit per organization, a ready comparison. Needs a key and approval to spend

## STRAT-029

**Accounting connections** · P1 · Blocked

- **Why:** Likely the first objection.
- **Depends on:** STRAT-012
- **Build:** QuickBooks Online, Xero, Google Sheets; OAuth, retries, no doubles.
- **Accepted when:** Verified in the official sandbox.
- **Tests:** `test_accounting` (26), browser walk-through with a stand-in; sandbox run still to do
- **Evidence:** `9680e43d`: built and tested against local stand-ins. Needs a developer app at each provider, then one command for each (`d520d703`)

## STRAT-030

**Download of everything an organization holds** · P1 · Done

- **Why:** Expected under GDPR and CCPA, eases leaving.
- **Depends on:** STRAT-012
- **Build:** Streamed ZIP of files, values, history; owners only.
- **Accepted when:** Original bytes and values equal the source.
- **Tests:** `test_organizations`, `journey.spec`
- **Evidence:** `services/archive.py`

## STRAT-031

**Two-factor sign-in** · P1 · Done

- **Why:** Protects against stolen passwords.
- **Depends on:** STRAT-003
- **Build:** TOTP and recovery codes; an organization can require it.
- **Accepted when:** Cannot be bypassed by a reset.
- **Tests:** `test_two_factor` (10), `two-factor.spec`
- **Evidence:** `477c8dda`

## STRAT-032

**Email a document in** · P2 · Not started

- **Why:** How suppliers send invoices.
- **Depends on:** STRAT-023
- **Build:** Address per organization, sender list.
- **Accepted when:** Attachment becomes a document.
- **Tests:** Backend test
- **Evidence:** none yet

## STRAT-033

**Bank statements** · P2 · Not started

- **Why:** Next most requested type, by hypothesis.
- **Depends on:** STRAT-008
- **Build:** Lines, balance check.
- **Accepted when:** Running balance reconciles.
- **Tests:** Accuracy gate
- **Evidence:** Recognized and stored only

## STRAT-034

**Single sign-on, independent penetration test, SOC 2** · P3 · Not started

- **Why:** Asked for by larger customers.
- **Depends on:** STRAT-023
- **Build:** Outside providers.
- **Accepted when:** Report by a third party.
- **Tests:** None
- **Evidence:** none yet

## STRAT-035

**Stop wrong values from passing as ready** · P0 · Done

- **Why:** Three wrong passes in 85 end trust.
- **Depends on:** STRAT-007
- **Build:** Trace each; second look at the page; compare with stored data; stricter identifiers, dates and suppliers.
- **Accepted when:** No wrong key value passed on new digital invoices.
- **Tests:** `test_extraction`, `evals/external.py`
- **Evidence:** `4001a85e` to `19d1a616`: 0 of 193 on the last new set. Two passed at first contact with German and French e-invoices; both causes fixed

## STRAT-036

**Value report** · P1 · Done

- **Why:** A firm must see whether checking beats typing.
- **Depends on:** STRAT-013
- **Build:** Measured review time, accuracy, price; estimates apart, from the customer's own numbers.
- **Accepted when:** Figures equal the records; a loss is shown as a loss.
- **Tests:** `test_insights`, `review-timer.test`, `journey.spec`
- **Evidence:** `aaf4b4c5`, `8f7d70b2`

## STRAT-037

**Release that goes back by itself** · P1 · Done

- **Why:** A bad release must not mean a day offline.
- **Depends on:** STRAT-020
- **Build:** Backup, build, start, check, else return.
- **Accepted when:** A broken version ends with the old one answering and no data lost.
- **Tests:** Rehearsed with a broken migration
- **Evidence:** `bebb0b5d`: 1 min 50 s

## STRAT-038

**Hostile documents and requests** · P0 · Done

- **Why:** Files come from strangers.
- **Depends on:** STRAT-006
- **Build:** Odd inputs on every route, XML and zip bombs, endless text, formulas.
- **Accepted when:** No server error, no hang, no write by a viewer.
- **Tests:** `test_hostile_input` (25)
- **Evidence:** `c4685bd1`; `5ba1375d`: PDFs open in a separate process with limits, tried in the container

## STRAT-039

**Read real invoices with unusual layouts better** · P0 · Done

- **Why:** 63% on real companies' invoices is too little.
- **Depends on:** STRAT-007
- **Build:** Trace each error; general rules; new real documents and new templates, scored once with a frozen reader; methods compared.
- **Accepted when:** Clearly better on unseen documents, and no wrong value passed. (99% was the wish; it is not reached.)
- **Tests:** `test_extraction_layouts`, `evals/external.py`, `evals/methods.py`
- **Evidence:** 68.2% to 92.6% on 37 real invoices, 81.7% to 94.8% on 68 invented ones, 0 passed wrong

## STRAT-040

**Pilot package** · P1 · Done

- **Why:** The owner has to be able to start without help.
- **Depends on:** STRAT-020, STRAT-036
- **Build:** Guide and check for each service, pilot plan with pass marks, known limits, release notes, honest price list.
- **Accepted when:** Every step names its setting, cost, check and remedy.
- **Tests:** `test_check_services`, `test_billing`
- **Evidence:** `55d0c849`; the providers' own pages were not walked through

## STRAT-041

**Guided setup and pilot measurement** · P1 · Done

- **Why:** What is left needs the owner, who must be able to do it without a developer. The pilot must not be able to fool itself.
- **Depends on:** STRAT-040
- **Build:** `scripts/launch.sh`, `backend/evals/pilot.py`, `scripts/test-in-docker.sh`.
- **Accepted when:** Every step states its cost and shows the exact command; nothing is pushed, bought or deployed by it; no key is printed; the reader cannot run before the answers are locked.
- **Tests:** `test_pilot`; each step tried by hand with right, wrong and hostile input
- **Evidence:** Rehearsed with 40 invented invoices. Real invoices, a real Stripe key and a real server: open
