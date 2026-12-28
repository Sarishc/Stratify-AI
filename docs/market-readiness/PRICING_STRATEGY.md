# Pricing

## Plans in the code (`backend/app/services/plans.py`)

| | Free | Starter | Growth | Business | Enterprise |
|---|---|---|---|---|---|
| Month | $0 | $59 | $199 | $599 | By agreement |
| Year (two months free) | | $590 | $1,990 | $5,990 | |
| Documents a month | 25 | 200 | 1,000 | 5,000 | |
| Members | 2 | 3 | 10 | 50 | |
| API and webhooks | | | Yes | Yes | |
| Price per document at the limit | | $0.30 | $0.20 | $0.12 | |

New customers can try Growth for 14 days, up to 100 documents, without a card. At a limit, uploads stop with an explanation. There are no surprise charges. Prices sit inside the ranges you proposed.

These are hypotheses. Per document they are below the reported Nanonets figure and above developer services such as Mindee; Dext prices by client or user, so compare on a real firm's numbers.

## What a document costs

| | Without AI reading (default) | With it |
|---|---|---|
| Computing | Below $0.0001. Measured: 0.37 processor-seconds for a digital page, 4.0 for a scan (`python -m evals.cost`). **Assumed:** a rented core is three times slower, $48 a month for four | Same |
| AI provider | $0 | **Estimates**, never measured: $0.0008 Haiku, $0.018 Sonnet, $0.036 Opus ([AI_EVALUATION.md](AI_EVALUATION.md)). The table below assumes $0.03 on every document; by default only doubtful documents are asked about |
| Stripe | [2.9% + $0.30](https://stripe.com/pricing) per card payment and [0.7%](https://stripe.com/billing/pricing) for subscriptions, for US cards | Same |

## Is it worth it to the customer?

The page **Value** answers this for each organization, from its own work: documents, accuracy, time spent checking, and price are measured or known; time and money saved are estimates, from two numbers the customer enters (minutes to type one, cost of an hour). It can show a loss.

An example, **with assumed numbers**: 5 minutes to type, 1 minute to check, $35 an hour. Each document then saves $2.33, and Starter pays for itself from 26 documents a month, Growth from 86. If checking takes 4 minutes, Starter needs 102, more than half its allowance. The time to check decides the sale, not the computing cost.

## Gross margin at the full allowance

Before support, hosting ($65 to $100 a month in total, [DEPLOYMENT_PLAN.md](DEPLOYMENT_PLAN.md)) and tax.

| Plan | Without AI | With AI on every document |
|---|---|---|
| Starter $59 | $56.6, 96% | $50.6, 86% |
| Growth $199 | $191.5, 96% | $161.5, 81% |
| Business $599 | $577.1, 96% | $427.1, 71% |

Hosting is a fixed cost: two Starter customers cover it, so computing does not decide the price. The time a person spends checking does, and that is the customer's cost.

Support is the real cost. At an assumed $40 an hour, one hour a month takes 71% of a Starter subscription. Onboarding must be self-service.

## Scenarios, not forecasts

| Monthly revenue | A mix that gives it | Customers | Needs |
|---|---|---|---|
| $295 | 5 Starter | 5 | Personal contacts |
| $1,010 | 7 Starter, 3 Growth | 10 | One firm type that refers others |
| $4,956 | 30 Starter, 13 Growth, 1 Business | 44 | An accounting connection proven with real books |
| $10,319 | 50 Starter, 28 Growth, 3 Business | 81 | A second channel, part-time support |
| $50,267 | 180 Starter, 130 Growth, 23 Business | 333 | A team, independent security review |

What it takes, with **assumed** rates: if 10% of trials buy and 3% of customers leave each month, then going from $1,000 to $5,000 in 9 months needs about 34 net new customers, about 41 gross, so about 410 trials, or 45 a month. If only 5% buy, 90 a month. If those numbers look out of reach, raise the average price before adding channels.

Spending to win a customer: with 3% leaving monthly, a Growth customer brings about $191 × 33 months = $6,300 of margin; at 6%, $3,150. Spend no more than a third of the lower figure until real data exists.

Operating cost at pilot size, assumed: hosting, email and monitoring $65 to $100, legal review once, and the founder's time.

## Decide with evidence

Ask pilot firms what they pay today, then name the price and stay quiet. Change prices if fewer than 1 in 4 of those who finish the trial buy *and* price is the stated reason, or if nobody hesitates at all.
