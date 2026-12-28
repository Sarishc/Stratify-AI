# Risks and blockers

Everything that waits for the owner, with steps and costs: [OWNER_ACTIONS.md](OWNER_ACTIONS.md).

## Risks

| Risk | Likelihood | Effect | Response |
|---|---|---|---|
| Customers' documents are read worse than test invoices | High: new real invoices gave 92.6% of key values and older ones 74%, invented ones 100%. Every real one went to a person | Review takes as long as typing | Measure before selling; start with firms that receive PDFs; AI reader as an option, not yet tried |
| The accounting connections behave differently with the real services | Medium | Wrong or missing bills in a customer's books | Hidden until configured; sandbox checklist first; unpaid bills or drafts only, never payments |
| A wrong value passes as ready | **Seen: 2 at first contact with German and French e-invoices** (both fixed), 0 of 275 on English digital invoices | Loss of trust, customer's loss | A person approves every document; say this in sales talks; the value report counts each case; treat each as urgent and add it to the test set |
| People approve without looking, because the software is usually right | Medium | A wrong value reaches the books | Compare a sample against the originals during the pilot; watch the measured time per document |
| The single machine fails | Medium | Hours offline, up to a day of work lost | Nightly backup elsewhere, rehearsed restore |
| Encryption key lost | Low | Every file unreadable | Keep a copy in a password manager |
| A hostile file attacks or blocks the reader | Low | Reading stops for everyone | PDFs open in a separate process with limits and no secrets; the known Pillow fault cannot be reached; weekly CI watches for new ones |
| Checking real invoices is no faster than typing | **Unknown, never measured** | Nothing to sell | [Pilot plan](../launch/PILOT_PLAN.md), week 0, before anything else |
| The host blocks email ports | Certain at DigitalOcean for 25, 465 and 587 | Nobody can sign up | Port 2587 is now the default for servers; `app.check_services email` says so |
| One person knows the system | Certain | Slow repair | These documents, tests, simple setup |
| Free capture tools from accounting vendors | High | Price pressure | Sell checking, not capture |
| Tests share their author's blind spots | High | Hidden mistakes | Independent security test; pilot users |
