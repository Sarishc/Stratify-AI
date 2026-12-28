# Set up the outside services

For someone who has not done this before. Every setting goes into the file `.env` in the project folder, one `NAME=value` a line, then `make up` (on a server: `docker compose up -d --wait`). Git ignores that file. **Never paste a key into a chat, an issue or a commit.**

| Service | Needed for a pilot? | Costs | State |
|---|---|---|---|
| [Domain](#1-domain-and-server) | Yes | About $1 to $2 a month (assumed) | **Simulated only**: checked on this computer |
| [Email](#2-email) | Yes | Resend: free up to 3,000 a month and 100 a day, then $20 a month | **Simulated only**: a local mail catcher |
| [Stripe test mode](#3-stripe-test-mode) | Yes | $0 | **Simulated only**: Stripe's own mock server and invented events |
| [QuickBooks sandbox](#4-quickbooks-online-xero-and-google-sheets) | If the customer uses it | $0 to try | **Simulated only**: a local stand-in |
| [Xero](#4-quickbooks-online-xero-and-google-sheets) | If the customer uses it | $0 for up to 5 connected companies, then 35 AUD a month | **Simulated only** |
| [Google Sheets](#4-quickbooks-online-xero-and-google-sheets) | No | $0 | **Simulated only** |
| [AI provider](#5-ai-provider) | No | An estimated $0.0008 to $0.036 a document | **Simulated only**: no real model has read anything |
| [Object storage](#6-object-storage) | No | First 10 GB free at Backblaze, then $6.95 a TB a month | **Simulated only**: an S3-compatible server on this computer |

"Simulated only" means our side is tested. It does not show that the real service agrees. After a real check passes, change its line here.

Prices were read on 28 December 2026: [Resend](https://resend.com/pricing), [Xero](https://developer.xero.com/pricing), [Backblaze](https://www.backblaze.com/cloud-storage/pricing). They exclude tax.

Four services have a check that says in plain words what is wrong. It sends no document:

```bash
docker compose exec api python -m app.check_services email you@example.com
```

Put `storage`, `ai` or `domain` in place of `email you@example.com` for the others.

## 1. Domain and server

**You need:** a domain, and a server with Docker ([which one, and how to install](../market-readiness/DEPLOYMENT_PLAN.md)).

1. Buy a domain at any registrar.
2. In its DNS settings add an **A record**: name `app` (or `test` for staging), value = the server's IP address.
3. In the server's firewall open ports **80** and **443** to everyone, and 22 to yourself. Nothing else.
4. On the server run `scripts/setup.sh staging test.example.com`. It writes `APP_URL`, `SITE_ADDRESS` and new secrets.
5. The certificate for https is fetched by itself at the first start.

**Check:** `docker compose exec api python -m app.check_services domain`

| It says | Do |
|---|---|
| Cannot be reached | `dig +short test.example.com` must print the server's address. A new record can take an hour |
| Certificate not valid yet | Port 80 must be open too. See `docker compose logs proxy`. After five failures Let's Encrypt makes you wait an hour |
| Start page or status not 200 | `docker compose ps`, then the logs of whatever is not healthy |

## 2. Email

Without it nobody can confirm an account. The steps are for Resend; any provider with SMTP works.

**You need:** `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`, `CONTACT_EMAIL`, `ALERT_EMAIL`.

1. Open an account at [resend.com](https://resend.com). Domains, **Add domain**.
2. Copy the records it shows (SPF and DKIM) into your domain's DNS. Add DMARC yourself: a TXT record named `_dmarc` with `v=DMARC1; p=none; rua=mailto:you@example.com`.
3. Wait until the domain is shown as verified.
4. API keys, create one with **sending access** for that domain only.
5. In `.env`:

```
SMTP_HOST=smtp.resend.com
SMTP_PORT=2587
SMTP_STARTTLS=true
SMTP_USER=resend
SMTP_PASSWORD=<the key>
EMAIL_FROM=Stratify AI <no-reply@example.com>
```

**Use port 2587, not 587.** DigitalOcean, the host we recommend, [blocks 25, 465 and 587](https://docs.digitalocean.com/support/why-is-smtp-blocked/) on every machine. Resend [also listens on 2587](https://resend.com/docs/send-with-smtp).

**Check:** `docker compose exec api python -m app.check_services email you@example.com`. Send to a Gmail and an Outlook address. In Gmail choose "Show original": SPF, DKIM and DMARC must say PASS.

| It says | Do |
|---|---|
| No connection | Wrong port, or the host blocks it |
| Refused user or password | The user is the word `resend`, the password is the key |
| Refuses to send from | The domain is not verified, or `EMAIL_FROM` uses another one |
| Works, but nothing arrives | Spam folder; then the provider's log |

## 3. Stripe test mode

Steps, the permissions of the key and the list of things to try: [STRIPE_SETUP.md](STRIPE_SETUP.md). No real money can move.

**You need:** a restricted key that starts with `rk_test_`, a webhook secret that starts with `whsec_`, and seven lines printed by one command. **Check:** the test in step 2 there runs a whole subscription inside Stripe.

| Problem | Do |
|---|---|
| Does not start, mentions a live key | You copied a live key. Use the test one |
| `stripe-setup` says permission denied | Give the key write access to the item it names |
| Paid, but the plan does not change | `stripe listen` is not running, or its secret is not in `.env`. The plan corrects itself within 6 hours |
| Webhook answers 400 | The secret belongs to another endpoint. Each has its own |

## 4. QuickBooks Online, Xero and Google Sheets

Steps for each provider: [INTEGRATIONS.md](INTEGRATIONS.md#quickbooks-online-xero-and-google-sheets). Start with the one your first customer uses.

**You need:** a client id and a secret for each. **Check:** `docker compose exec api python -m app.accounting_check quickbooks you@example.com` (or `xero`, `google_sheets`). It writes invented records and refuses a real company.

| Problem | Do |
|---|---|
| The provider's page says the redirect address does not match | It must equal the table in INTEGRATIONS.md to the letter, including http or https and no slash at the end |
| Not offered under Settings, Accounting | Id or secret is missing, or `make up` was not run again |
| Google: "app has not verified" | Add your address as a test user |
| Google stops after a week | The app is still in "Testing"; Google ends permissions after 7 days |
| Xero refuses a sixth company | The free tier allows 5 connections |
| QuickBooks connects but the check refuses | `QUICKBOOKS_SANDBOX=true` and development keys must go together |

## 5. AI provider

Optional and off. The built-in reader does everything without it. Read [AI_EVALUATION.md](../market-readiness/AI_EVALUATION.md) first: it lists the models, their prices and which ones keep requests for 30 days.

**You need:** `ANTHROPIC_API_KEY`, `AI_MODEL`, and the two prices that belong to it.

1. At [platform.claude.com](https://platform.claude.com) make a workspace of its own with a **monthly spending limit**, then a key inside it.
2. Put the key and model in `.env`. Leave `AI_ENABLED=false`.
3. **Check:** `docker compose exec api python -m app.check_services ai`. It asks only whether the key and model exist, and costs nothing.
4. Measure on invented documents with a sum you choose: commands in AI_EVALUATION.md.
5. Only then set `AI_ENABLED=true`. Each organization still has to agree before any of its text is sent.

For another service, or a model on your own machine, set `AI_PROVIDERS=compatible` and the `AI_COMPATIBLE_…` lines.

| It says | Do |
|---|---|
| Does not know this key | Copied incompletely, or deleted |
| No model of that name | Spelling of `AI_MODEL` |
| Documents say the AI could not be asked | Credit or limit used up, or the provider is down. The document goes to a person; "Read again" tries once more |

## 6. Object storage

Not needed for a pilot: files are on the server's disk, encrypted, and in the backup. Useful as a **second place for backups** from the first day (`BACKUP_REMOTE`), and for documents above about 100 GB. Example: Backblaze B2.

**You need:** `STORAGE_BACKEND=s3`, `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`.

1. Create a **private** bucket. Turn on versioning if it holds documents.
2. Application keys, add a key for **that bucket only**, read and write, with "allow listing all bucket names". The master key does not work here. The secret is shown once.
3. The bucket's page shows the endpoint, such as `s3.us-west-004.backblazeb2.com`. Put `https://` before it. The region is the middle part, `us-west-004`.

**Check:** `docker compose exec api python -m app.check_services storage`. It writes, reads and deletes one small encrypted file. For backups, run `scripts/backup.sh` and look into the bucket.

**Do not switch an installation that already holds documents:** nothing moves the old files yet.

| It says | Do |
|---|---|
| NoSuchBucket | Name or region is wrong |
| InvalidAccessKeyId, SignatureDoesNotMatch | Copy id and secret again |
| AccessDenied | The key lacks one of read, write, delete, list |
| InvalidArgument, NotImplemented | Set `S3_SERVER_SIDE_ENCRYPTION=false`. Files are encrypted before sending anyway |
