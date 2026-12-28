# Release candidate 1.0.0-rc.3

For a controlled pilot. **Not yet approved for customers:** what is missing is in [OWNER_ACTIONS.md](../market-readiness/OWNER_ACTIONS.md). The tag is `v1.0.0-rc.3`, on the branch `release/1.0.0-rc.3`. Nothing is deployed. `rc.1` and `rc.2` were local tags and are not published.

## What belongs to it

| Need | Where |
|---|---|
| Install on this computer | `make up`; dependencies are locked, images are built from the repository |
| Install on a server | [DEPLOYMENT_PLAN.md](../market-readiness/DEPLOYMENT_PLAN.md#first-installation); refuses to start with unsafe settings |
| Everything the owner has to do, step by step | `make launch` |
| Outside services | [SERVICES.md](SERVICES.md) |
| Release, going back | `scripts/deploy.sh <tag>`; goes back by itself if the new version does not become healthy |
| Backup, restore | `scripts/backup.sh`, `scripts/restore.sh`; rehearse with `scripts/test-restore.sh` |
| Alerts | Email to `ALERT_EMAIL`; an outside monitor is still to be set up |
| Demo | `make seed` makes an organization named "Demo (synthetic data)" with 28 invented documents. Not for a customer's server |
| First week, support | [CUSTOMER_ONBOARDING_AND_SUPPORT.md](CUSTOMER_ONBOARDING_AND_SUPPORT.md); articles for customers at `/help` |
| Prices | `/pricing` shows the limits the software enforces, and names an accounting connection only if it is set up |
| Pilot and its pass marks | [PILOT_PLAN.md](PILOT_PLAN.md) |

## Changed since rc.1

- Answers to real invoices are no longer part of the repository, and a check refuses private files.
- **The text-recognition library no longer reports to Microsoft.** Until rc.1 it connected there each time it was loaded. Its maker describes this as trace events about the software's use.
- Guided setup (`make launch`) and pilot measurement (`make pilot`).
- `scripts/test-restore.sh <file>` restores the real backup with the real passphrase. Before, on a server, it would have put a copy off-site that nobody could open.
- `make secrets` no longer objects to your own `.env`.
- The Stripe test needs only Docker. Before, it could not have run on your computer.

## Known limits

Tell a pilot customer these before they start.

**Reading**

- Made for digital PDF invoices in English. Expect a question on most documents with an unusual layout.
- Photographed receipts always go to a person. Handwriting is not read.
- Supplier names that appear only in a logo are often missed.
- Invoices that show a cash and a card price need a person to choose.
- Bank statements and financial reports are stored, not read. A file with several invoices is read as one.
- At most 20 MB, 50 pages and 15,000 characters a page. A file that takes longer than two minutes to open is refused.

**Working with it**

- Accounting connections have never met the real QuickBooks, Xero or Google. Until then: Excel, CSV or JSON.
- No documents by email, no single sign-on, no phone app.
- Tried in Chromium only, not in Safari or Firefox.

**Running it**

- One server. If it fails, expect hours offline and up to 24 hours of lost work.
- No virus scan of uploads. Not tested by an outside security firm. No SOC 2 or similar certificate.
- Prices are a guess that no customer has confirmed.

## Staging, in order

Nothing here has been bought or started. Cost: $24 a month, billed by the second, plus the domain.

1. Buy the $24 machine and point `test.<domain>` at it. Check: `app.check_services domain`.
2. Email. Check: `app.check_services email`, to Gmail and Outlook.
3. Stripe test key. Check: the list in STRIPE_SETUP.md.
4. Outside monitor on `/api/v1/status`; stop the worker once and see that it calls you.
5. `scripts/backup.sh`, copy elsewhere, then `scripts/test-restore.sh`.
6. Release this tag with `scripts/deploy.sh`, then the previous one, to see going back work there.
7. Run the browser tests against it, and time ten documents.
8. Remove the machine if the pilot is not close.
