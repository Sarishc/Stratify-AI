# Readiness assessment

28 December 2026, fifth pass, by the author of the changes. Not an independent review.

| Level | Ready? | Because |
|---|---|---|
| On one machine | **Yes** | Full journey, failures, alerts, restore, release and rollback pass in containers |
| Staging | **Prepared, not done** | Settings, release script and object storage were rehearsed locally. No server, no HTTPS yet |
| Paid pilot | **No** | Four P0 tasks are open and all wait for the owner: customers' own documents, a real Stripe test, staging, legal review |
| General production | **No** | Also needs the pilot, an outside security test and live payments |

What to do about it: [OWNER_ACTIONS.md](OWNER_ACTIONS.md).

## Launch gates

**Verified** means seen working on this machine on 28 December 2026, never on a server. **Implemented, unverified** means built and tested only against stand-ins. Every blocked item is in [OWNER_ACTIONS.md](OWNER_ACTIONS.md).

### Must be passed before a paid pilot

| Gate | State | Evidence, or what is missing |
|---|---|---|
| A customer's own invoices are read well enough | **Externally blocked** | Needs the documents. Tool ready: `make pilot`. Pass marks: [PILOT_PLAN.md](../launch/PILOT_PLAN.md) |
| Checking is faster than typing | **Externally blocked** | Never measured; needs people and real invoices. Tool ready |
| No wrong value passes as ready | Verified on test documents | 0 of 193 new digital invoices; the real ones all went to a person |
| A person approves everything | Verified | No API key can approve; nothing goes to accounting before approval |
| Tenant isolation, sign-in, roles | Verified | Every object route and the database |
| Hostile files | Verified, also in the container | 25 cases; the stall found this round is fixed |
| Leaked keys dealt with | Verified as far as possible | The owner's word that they were never deployed or reused. In addition: no published code read the encryption key, and GitHub held no secrets or deployments. [Checklist](CREDENTIAL_REMEDIATION.md#checklist-for-the-repository) |
| Stripe test mode | **Externally blocked** | Requests accepted by Stripe's mock server; needs a test key. Until this pass the instructions could not have worked on your computer; they do now |
| Staging over HTTPS, real email | **Externally blocked** | Needs a server, a domain and an email account |
| Outside monitor, backup at another company | **Externally blocked** | Needs accounts |
| Terms, privacy, processor agreement | **Externally blocked** | Drafts; needs a lawyer |

### Everything else

| Item | State | Evidence, or what is missing |
|---|---|---|
| Backend tests | Verified | 372 pass; 6 more need Stripe or S3. Coverage was 89% in the pass before |
| Frontend tests | Verified | 27 pass; types and lint clean |
| Browser tests | Verified | 18 of 18 in Chromium, against the running containers |
| Browsers other than Chromium | Incomplete | Never tried |
| Ordinary digital invoices in English | Verified, on invented documents | 1,000 of 1,000 key values ([EVALUATION.md](EVALUATION.md)) |
| Real invoices, 99% | Incomplete | 92.6% on 37 new ones, 74.1% on 11 older |
| Photographed receipts | Incomplete | All go to a person, by rule |
| AI reading | Implemented, unverified | No real model has been asked |
| Plans and limits | Verified | With invented Stripe events |
| QuickBooks, Xero, Google Sheets | Implemented, unverified | Pass against stand-ins; one command each once you have developer apps |
| No secrets in tracked files, none in logs | Verified | gitleaks; 96 customer values searched for in the logs |
| Vulnerable packages | Verified | npm 0; Python 1 (Pillow), shown to be out of reach |
| Key rotation | Verified | Rehearsed in containers |
| Independent security test | Incomplete | Self-reviewed only |
| Load | Verified, on a laptop | 123 documents a minute; 205 requests a second, no errors, 95% under 0.25 s. Not repeated in this pass |
| Backup and restore | Verified | 148 documents, counts equal, every file opens, 15 to 24 s. The drill used to test a backup with a throwaway password and would have copied it off-site; it now restores the real one |
| Failure and recovery | Verified | Database and Redis: 503 at once, 200 within 2 s of return. Worker: noticed after about 3 minutes |
| Release and automatic return | Verified earlier on 28 December | 1 min 50 s; its script has not changed since |
| Object storage | Implemented, unverified | Passed earlier against a stand-in; not repeated, its code has not changed |
| GitHub checks | Verified | All five jobs passed at the [first run](https://github.com/Sarishc/Stratify-AI/actions/runs/52401137072): 373 backend, 27 frontend and 18 browser tests, restore, secrets, packages. The deploy workflow has never run |
| Guided setup | Implemented, unverified | `make launch`: tried with right, wrong and hostile input; no key was shown. The steps at the providers were not walked through |
| Pilot measurement | Verified, on invented invoices | `make pilot`: a full rehearsal with 40 invented invoices and invented times. **It proves the tool, not the product** |
| Nothing is sent out by the reader | Verified, repaired in this pass | The text-recognition library reported to Microsoft; now off, and no name was looked up in a repeat |
| Value report | Verified | No customer has used it |
| License and visibility | Externally blocked | Your decision |

## Scorecard

10 means nothing important is missing for selling openly.

| Area | First pass | 27 Dec | Now | Why not more |
|---|---|---|---|---|
| Product functionality | 7 | 8 | 8 | Accounting connections have never met the real services; no email-in or statements |
| Frontend | 7 | 7 | 7 | Automated accessibility checks only; Chromium only |
| Backend | 8 | 8 | 8 | Never run for days or on a server |
| AI extraction reliability | 4 | 5 | 6 | Very good on ordinary digital invoices, which were invented. 92.6% on 37 new real ones, 74% on eleven others, all of them sent to a person. No customer document; no AI model tried |
| Security | 6 | 7 | 7 | Self-reviewed; old development keys remain readable in public history; no virus scan |
| Data privacy | 6 | 6 | 7 | Consent now names company and model, and no other model can step in. Legal texts are drafts |
| Testing | 8 | 8 | 8 | Stripe, AI and accounting are stand-ins |
| Scalability | 6 | 6 | 6 | A laptop; one machine; no failover |
| Deployment readiness | 5 | 6 | 7 | Releases and rollback rehearsed locally; no server, domain or email provider |
| Commercial readiness | 3 | 3 | 3 | A value report helps a pilot, but there are no customer talks, no pilot, no approved terms |

## The question that decides most

Is checking faster than typing, on *your customers'* invoices? **We do not know: nobody has been timed.** Week 0 of the [pilot plan](../launch/PILOT_PLAN.md) answers it with 40 documents and half a day. That should come before any further feature.
