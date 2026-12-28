# Try the payments in Stripe's test mode

Nothing here can move money. The software refuses a live key unless `STRIPE_ALLOW_LIVE=true`; leave that out. Cost: nothing. Time: about an hour. `scripts/launch.sh stripe` guides you through all of it; the text below explains each step.

## 1. Get a test key

1. Sign in at [dashboard.stripe.com](https://dashboard.stripe.com) and open a **sandbox** (or switch on test mode). A new sandbox for Stratify keeps it apart from other work.
2. Developers, API keys, **Create restricted key**. Give **write** access to Products, Prices, Customers, Subscriptions, Checkout Sessions, Customer portal, Invoices, PaymentMethods and Test clocks, and **read** access to Events. It starts with `rk_test_`. The ordinary `sk_test_` key also works, but can do more than is needed.
3. Never paste a key into a chat, an issue or a commit. It goes into `.env`, which Git ignores, or into the prompt below.

## 2. Let Stripe run the whole life of a subscription

This moves time inside Stripe, so a renewal and a declined card really happen there: subscribe, pay, activate, plan limits, upgrade, renew, decline, pay again, cancel, end. Stripe's own messages are delivered to our endpoint late and out of order. It deletes its test customer at the end. The first line asks for the key without showing it.

```bash
read -rs "STRIPE_SANDBOX_KEY?Stripe test key: " && export STRIPE_SANDBOX_KEY
```
```bash
scripts/test-in-docker.sh tests/live/test_stripe_sandbox.py -v
```

It needs only Docker and uses its own empty database, which is removed afterwards.

It has never been run with a real key. With an invented one it reached Stripe and was refused, as it should be. Each request it makes was accepted by Stripe's own mock server, so a failure would most likely be about timing or behaviour, and is worth reading.

## 3. Go through it as a customer

The one thing step 2 cannot do is type a card into Stripe's page.

1. Put the key in `.env` as `STRIPE_SECRET_KEY`, then `make up`.
2. Make the plans and the customer portal, and put the seven lines it prints in `.env`:

```bash
docker compose exec api python -m app.admin stripe-setup
```

3. Let Stripe's messages reach this machine. The command prints a secret that starts with `whsec_`; put it in `.env` as `STRIPE_WEBHOOK_SECRET`, run `make up` again and leave the command running.

```bash
stripe listen --events customer.subscription.created,customer.subscription.updated,customer.subscription.deleted --forward-to localhost:3000/api/v1/billing/webhook
```

4. Work through this list. Any later date and any CVC will do.

| Do | Expect |
|---|---|
| Register and confirm the email address | A 14-day trial at the Growth level, limited to 100 documents |
| Billing, choose Starter, pay with 4242 4242 4242 4242 | Plan "Starter" at once; 200 documents a month |
| Create an API key | Refused: that needs Growth |
| Manage subscription, change to Growth | Charged at once; the API key can now be made |
| Change to Starter | A note that it starts when the paid period ends |
| Cancel | Works until the period ends, then Free |
| Subscribe again with 4000 0000 0000 0341 | Stripe declines the payment; the plan does not change |
| Stop `stripe listen`, change the plan, open Billing | The plan corrects itself within 6 hours |

5. In Stripe, Billing, Subscriptions and emails: choose what happens after the last failed attempt, **cancel** or **mark unpaid**. Both end paid access here.

## On a server

Add a webhook for `https://<domain>/api/v1/billing/webhook` with the same three events, and use its own secret. Going live needs a live key, `STRIPE_ALLOW_LIVE=true`, tax settings, and your decision.

Sources: [test cards](https://docs.stripe.com/testing), [test clocks](https://docs.stripe.com/billing/testing/test-clocks), [restricted keys](https://docs.stripe.com/keys/restricted-api-keys).
