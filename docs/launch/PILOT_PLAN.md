# Pilot: does it save time, and is it right?

Four weeks with one to three firms that receive **digital PDF invoices in English**. **Nobody has been timed yet.** Until this is done we do not know whether checking in Stratify is faster than typing.

## Before it starts

- [ ] Every blocking item in [OWNER_ACTIONS.md](../market-readiness/OWNER_ACTIONS.md) is done
- [ ] Written agreement: what is measured, who sees the documents, the day they are deleted, up to 24 hours of possible data loss, price afterwards
- [ ] The firm knows the [limits](RELEASE_CANDIDATE.md#known-limits), and that a person approves every document

## Week 0: a fair comparison

Uses 40 invoices from at least 10 suppliers, taken as they come from last month. Half a day for two people of the firm.

A tool keeps the comparison honest. It will not read before the answers are locked, refuses answers changed afterwards, keeps the first reading, and never moves the marks below. It works without a network connection.

| Do | What happens |
|---|---|
| `make pilot DO=start PERMISSION='signed by …' DELETE_BY=2027-02-28` | Makes the folder and the sheet for the answers |
| `make pilot DO=freeze` | Locks the answers, makes two fair piles and the timing sheet |
| `make pilot DO=read` | Reads each invoice once and keeps the result |
| `make pilot DO=report MONTH=300 HOURLY=40 PRICE=59 MONTHLY_COST=80` | Compares, with your own numbers in place of these |
| `make pilot DO=errors` | Lists each wrong value. After that this pile is no longer unseen, and a repair needs other invoices |

The letter to have signed first: [PILOT_PERMISSION.md](PILOT_PERMISSION.md).

The same steps in words:

1. **Answers first.** Someone writes supplier, number, date, currency, total and tax of all 40 in a spreadsheet, before the software has read them. A second person checks 10.
2. Split into A and B, 20 each, so that both have similar suppliers. The tool does this.
3. Person 1 types A into the accounting software and checks B in Stratify. Person 2 does the opposite. This way neither a fast person nor an easy pile decides the result.
4. First let each do five others in Stratify for practice. These do not count.
5. Time each document with a phone, from opening to finished. Include uploading in Stratify's time, and importing or sending to the accounting software.
6. Compare what each person ended with against the answers, for both ways. Typing makes mistakes too.

Enter the typing time under **Value**. The product uses it instead of its own guess of 5 minutes.

## Weeks 1 to 4: normal work

| Question | How it is measured | Where |
|---|---|---|
| Is the reading right? | Values left unchanged by the reviewer; plus a sample below | Value (measured) |
| How long does checking take? | Active time in the review page | Value (measured) |
| How long does typing take? | Week 0 | Entered by the firm |
| How often is something corrected? | Documents and values changed | Value; Activity log |
| What does a document cost us? | Server, email and AI cost divided by documents | Monthly bills |
| How many need a person's attention? | Approved documents the reader had doubts about | Value (measured) |
| Are they satisfied? | Three questions, weekly | Below |
| What was saved? | (typing − checking) × documents × hourly wage − price | Value (estimate) |

**Every Friday** take 20 approved documents at random and compare them with the originals. This is the only way to find a wrong value that everybody accepted.

**Every Friday ask:** How much did it help this week, 1 to 5? What annoyed you most? Would you be disappointed if we took it away: very, a little, no?

## Accept or stop

| Measure | Go on | Repair, then measure again | Stop |
|---|---|---|---|
| Wrong key value in a document shown as **ready** | 0 | 1, understood and fixed | 2 or more |
| Totals right, before correction | 98% or more | 95 to 98% | Below 95% |
| All key values right, before correction | 85% or more | 70 to 85% | Below 70% |
| Ready without a question | 60% or more | 30 to 60% | Below 30% |
| Time against typing, middle document | 30% less or better | 0 to 30% less | Slower |
| Errors left after a person approved | No more than by typing | | More than by typing |
| Satisfaction, last week | 4 or more | 3 | Below 3 |
| Will pay the agreed price | Yes | At a lower price | No |

These limits are our choice, not an industry rule. Set them with the firm before starting and do not move them afterwards. The first six are also fixed in `backend/evals/pilot.py`; change both before you begin.

**What 40 documents can and cannot show.** They show a large difference in time. They cannot prove 99% accuracy: with 0 wrong in 40 the true rate can still be about 7%, with 0 in 300 about 1%. Report the number of documents next to every percentage.

## What we expect today

From tests, not customers ([EVALUATION.md](../market-readiness/EVALUATION.md)):

- **Ordinary layouts:** most documents ready at once. Checking should beat typing.
- **Real invoices with unusual layouts:** 74 to 93% of key values right, and on both sets of real invoices **every** document went to a person. There the gain comes only from typing less, and may be small or nothing.

So the first firm's suppliers decide the result. Test their 40 documents before promising anything.

## Afterwards

Write one page: the table above with real numbers, the three worst documents, and go on, repair or stop. Delete the documents on the agreed day (Settings, Organization) and confirm it in writing.
