# Launch checklist

A box is ticked only where evidence exists in this repository.

## Works on one machine

- [x] One command starts everything
- [x] Whole customer journey in a browser, normal and failing
- [x] Tenant isolation tested on every object route and in the database
- [x] Plan limits and payment events, with simulated Stripe; requests accepted by Stripe's own mock server
- [x] Backup restored, version rolled back, worker killed, Redis and database stopped
- [x] Speed measured
- [x] A broken release goes back by itself
- [x] The customer can see whether it saves time and money
- [x] A hostile PDF cannot stop reading or previews; key rotation rehearsed; no customer data in logs
- [x] A command checks email, storage, AI key and domain and says what is wrong

- [x] Guided setup and pilot measurement rehearsed, with invented invoices

## Before the first pilot customer

`make launch` guides through most of these.

- [ ] Week 0 of the [pilot plan](../launch/PILOT_PLAN.md): 40 documents, checking timed against typing
- [ ] 100 real documents measured against its pass marks
- [ ] Stripe test mode: subscribe, fail a card, upgrade, cancel
- [ ] Staging over HTTPS; journeys and restore pass there
- [x] CI green on GitHub
- [x] Leaked keys dealt with: the owner confirmed they were never deployed or reused; the new version refuses the encryption key
- [ ] Terms, privacy and processor agreement approved by a lawyer; draft mark removed
- [ ] Email domain with SPF, DKIM and DMARC; confirmation mail reaches Gmail and Outlook
- [x] Alert emails; a provoked one received locally
- [ ] Outside monitor on `/api/v1/status`; logs kept off the machine; `ALERT_EMAIL` receives on the server
- [ ] Nightly backup copied elsewhere; encryption key and passphrase stored separately
- [ ] `CONTACT_EMAIL` set and answered
- [ ] Disk encrypted, SSH by key only, automatic system updates
- [ ] Written pilot agreement: scope, price, deletion date, up to 24 hours of possible data loss

## Before selling openly

- [ ] Four pilot weeks without a wrong value passed as ready
- [ ] Live Stripe keys, approved by the owner; one real payment and refund
- [ ] Independent security test, high findings fixed
- [x] Two-factor sign-in
- [ ] One accounting connection, checked in the official sandbox (built, see INTEGRATIONS.md)
- [ ] Safari and Firefox checked, and one session with a screen-reader user
- [ ] Tax on subscriptions decided with an accountant
- [ ] License decided
