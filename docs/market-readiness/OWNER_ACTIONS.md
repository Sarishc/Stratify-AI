# What only you can do

28 December 2026. Everything here needs your account, your money, your signature or your decision. Items 1, 2, 7 and 8 block a paid pilot. Never paste a key into a chat, an issue or a commit.

**Start here.** This shows what is done, what is next and what it costs, and guides you through each step:

```bash
make launch
```

It never pushes, publishes, buys or deploys. It shows you the exact command, then checks the result. "Checked" was seen by a command; "said" is only your word. The numbers below explain the reasons.

| # | Action | Blocks the pilot? | Your time (guess) | Cost |
|---|---|---|---|---|
| 1 | About 100 real invoices, with permission, and half a day of timing | **Yes** | A day | $0 |
| 2 | Stripe test key | **Yes** | 1 hour | $0 |
| 3 | AI key and an approved sum | No | 15 minutes | About $0.10 to $5 |
| 4 | Developer apps at Intuit, Xero, Google | No | 1 hour each | $0 to try |
| 5 | Leaked keys: check whether they were used | Done 28 December 2026 | | $0 |
| 6 | Repository: push, visibility, license | No, but do it before the first customer | 15 minutes | $0 |
| 7 | Server, domain, email, outside monitor | **Yes** | Half a day | $24 to test, then about $65 to $85 a month |
| 8 | Lawyer for terms, privacy, processor agreement | **Yes** | | Ask for a fixed price |
| 9 | Talk to 15 firms | No, but it decides whether to go on | Weeks | $0 |

| Order | Step | Item | Cost |
|---|---|---|---|
| 1 | `scripts/launch.sh keys` (done) | 5 | Free |
| 2 | `scripts/launch.sh repo` | 6 | Free |
| 3 | `scripts/launch.sh invoices` | 1 | Free |
| 4 | `scripts/launch.sh stripe` | 2 | Free |
| 5 | `scripts/launch.sh server` | 7 | $24 a month, plus about $1 to $2 for the domain (assumed) |
| 6 | `scripts/launch.sh email`, `monitor`, `backup` | 7 | Free to start |
| 7 | `scripts/launch.sh legal` | 8 | A fee |

Step 3 tells you most about whether this can be sold. Consider doing it before you spend anything on 5 to 7.

## 1. Real documents

On 37 new real invoices the reader got 92.6% of key values right, and every one needed a person. Whether that is faster than typing has **never been measured**. [PILOT_PLAN.md](../launch/PILOT_PLAN.md) has the full method and the pass marks; week 0 needs only 40 documents.

1. Choose one kind of customer first. Firms that receive **digital PDF invoices in English** suit the product best today.
2. Get written permission: what the documents are used for, who sees them, when they are deleted.
3. About 100 documents from at least 20 suppliers, taken as they come. Do not pick clean ones.
4. `make pilot DO=start` and follow what it says. You write down the right values **before** the software may read; the tool enforces that.
5. It runs without any network connection, so the invoices cannot leave your computer. They are kept in `backend/data/pilot`, which Git ignores.

Go ahead only if no wrong key value passed as ready, amounts are right on 98%, and fewer than 40% need a person. With none wrong in 100 the true rate can still be about 3%, so keep the approval by a person.

Then time people both ways as in week 0 of the pilot plan. `make pilot DO=report` compares everything with the pass marks. Enter the typing time under **Value**.

**Setting up any service in items 2, 3, 4 and 7:** [SERVICES.md](../launch/SERVICES.md) has beginner's steps, costs, a check and what to do when it fails.

## 2. Stripe test key

Steps, exact permissions and the list of things to try: [STRIPE_SETUP.md](../launch/STRIPE_SETUP.md). Use a sandbox and a restricted key that starts with `rk_test_`. The software refuses a live key. Going live is a separate decision, later.

## 3. AI key and a sum

Optional. The built-in reader leaves little to gain on ordinary digital invoices; scans and odd layouts are where AI may help. Steps: [AI_EVALUATION.md](AI_EVALUATION.md). Only invented documents are sent. Decide:

- the most it may cost: an estimated $0.08 for Haiku, about $5 for all three models;
- whether 30-day retention at Anthropic is acceptable. The default model, Claude Opus 5.6, requires it; Haiku and Sonnet do not.

## 4. Accounting developer apps

Start with the one your first customer uses. Xero's free tier allows 5 connected companies. Steps for each: [INTEGRATIONS.md](../launch/INTEGRATIONS.md). One command then runs the whole check against the test company, and refuses a real one.

## 5. Leaked keys

**Done.** You confirmed on 28 December 2026 that the values were only for local development, never deployed and not used elsewhere. The rest is kept for reference.

The old public history holds a sign-in secret, an encryption key and a database password. Your steps are 5 to 12 of the [checklist](CREDENTIAL_REMEDIATION.md#checklist-for-the-repository). Follow step 1 of [CREDENTIAL_REMEDIATION.md](CREDENTIAL_REMEDIATION.md) to see whether they were ever used, and replace them where they were. **Decide** whether the history should be rewritten. My advice: not needed once the values are dead.

## 6. Repository

- **Visibility:** you decided to keep it public. My advice was private, because everybody can now read the reading rules: [LICENSING.md](LICENSING.md).
- **Release branch:** `release/1.0.0-rc.3` starts from `main` and holds the finished work without any answers to real invoices. GitHub's checks run on its draft pull request. Do not merge before they are green.
- Turn on two-factor sign-in at GitHub.
- **License:** decide. Without one, nobody else may use the code, although they can read it. The old README on `main` says MIT; merging this branch corrects that.

## 7. A server

Comparison and steps: [DEPLOYMENT_PLAN.md](DEPLOYMENT_PLAN.md). Recommended: DigitalOcean, the $24 machine for a test and the $48 one for the pilot. You need:

- a server account with a spending limit, and an SSH key;
- a domain, with an A record that points to the server;
- an email provider, with SPF, DKIM and DMARC records. **DigitalOcean blocks the usual ports 25, 465 and 587**; use 2587 with Resend (already the default);
- an outside monitor on `https://<domain>/api/v1/status` (free plans exist);
- a place at another company for backup copies;
- a password manager for the encryption key and the backup passphrase. **If the encryption key is lost, every stored file is lost.**

## 8. Lawyer

Drafts are at `/terms` and `/privacy`, and sign-up already asks people to accept them. Ask for: both texts, a processor agreement with the list of sub-processors, liability for wrong values, and the pilot agreement. An accountant should say whether you owe sales tax or VAT on subscriptions.

## 9. Customers

Script and offer: [POSITIONING_AND_SALES.md](../launch/POSITIONING_AND_SALES.md). No software replaces this.
