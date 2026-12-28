# Positioning, first customers, sales

## Positioning

For bookkeeping firms and small finance teams that retype supplier invoices, Stratify reads the document, recalculates it, and shows what to check. Unlike capture tools that hand over values to trust, every value points to its place on the page.

**Ideal first customer:** a bookkeeping firm of 3 to 15 people with 10 or more clients, 300 or more supplier documents a month, mostly digital PDFs, and software that imports CSV.
**Not yet:** mostly scans or photos, bank statements, or a firm that needs a proven QuickBooks or Xero connection today.

## First five paying customers

1. List 40 firms from personal contacts and local professional bodies. Ask for 20 minutes about how they work, not for a demo. Hold 15 talks and record the answers to the hypotheses in [MARKET_ANALYSIS.md](../market-readiness/MARKET_ANALYSIS.md).
2. Offer 5 of them a four-week pilot after [PILOT_PLAN.md](PILOT_PLAN.md): up to 200 real documents, with written consent and a deletion date.
3. Measure with them, on their documents: share right without a touch, minutes per document before and after, errors that got through. The page **Value** shows all three; let them time ten documents by hand first.
4. Agree the price at the start: "If it saves you two hours a week, it is $59 a month. Fair?"
5. Ask each satisfied firm for two introductions.

Stop and rethink if fewer than 3 of 15 will start a pilot, or if a wrong value passes as ready.

## Demonstration, 8 minutes

Use `make seed` (invented documents). Better: their own invoice.

1. Upload three invoices together. One has a wrong sum. *(1 min)*
2. Open the wrong one. Read the warning aloud; show where the total stands on the page. *(2 min)*
3. Correct it. The other doubts settle. Approve with the keyboard. *(1 min)*
4. Upload the same invoice again as a new file. It is held as a possible duplicate. *(1 min)*
5. Search the vendor, export to Excel, open it. *(1 min)*
6. Show the history: who changed what. *(1 min)*
7. Say what it does not do. Then ask which part of their week this touches. *(1 min)*

## Questions they will ask

| Question | Honest answer |
|---|---|
| How accurate is it? | "On invented test documents, very. On yours, unknown, so let's measure 50 of them together. It tells you when it isn't sure." Never quote a percentage |
| QuickBooks or Xero? | "It is built, but I have not yet proven it with the real service. Until then you import a CSV. Tell me which one you use: I will prove that one first." (Change this once the checklist in INTEGRATIONS.md is done.) |
| Where do documents go? | "They're read on our own server and stored encrypted. No AI provider sees them unless you switch that on." |
| SOC 2? | "No." |
| Why not Dext? | "If you're happy with it, stay. If your trouble is checking what it read, try ten documents here." |
| Can it pay suppliers? | "No, on purpose." |

## Never say

Compliant or certified, a percentage of accuracy, a competitor's weakness we have not tested, customers or quotes we do not have, "saves $X per invoice".
