# How well documents are read

Measured 28 December 2026 with `python -m evals.external` and `python -m evals.benchmark`. The product's own reader only: the AI option was off and has never been run live.

"Key values" are supplier, number, date, currency and total. "Passed" means shown as ready, with no doubt raised. A person still approves every document.

## The short version

- **Ordinary digital invoices in English: 1,000 of 1,000 key values right** on 200 new documents, 96.5% passed, none of them wrong. They are invented by one publisher in eight layouts, so this is a narrow result. With none wrong in 193, the true rate of wrong passes could still be about 1.6%.
- **Real invoices of companies the reader had not seen: 92.6% of key values right** (37 invoices of American broadcasters; 68.2% before this round). On 29 of 37 every key value was right. **All 37 went to a person.**
- **The eleven real invoices that scored 63% now score 74.1%.** We have looked at them, so this is repair, not proof. All go to a person.
- **99% on real documents is not reached, and we do not claim it.**
- **Photographed receipts are not good enough to rely on.** All go to a person, by rule.
- **None of these are your customers' documents.** That test is still open (STRAT-008).

## This round: real and unseen layouts

**Why the real invoices failed.** Every wrong value was opened. The causes: the customer or an agency taken for the supplier; two labels in one box ("Invoice # / Date"); a period or an order date taken for the invoice date; an agency's commission between the gross and the amount due; supplier names that exist only in a logo; and years before 2000 refused. All but the logos were repaired in general rules, not for single documents.

**How the test was kept honest.** The reader was frozen (its commit is in the local history). For the broadcasters the answers were then written down from pictures of the pages, before the reader saw them, and the gross amounts agree with those Google published. Each set was scored once.

| Set, first contact | Documents | Key values right, before | **After** | Every key value right, before | **After** | To a person | Passed wrong |
|---|---|---|---|---|---|---|---|
| Broadcasters: real, digital, English | 37 | 68.2% | **92.6%** | 16% | **78%** | 100% | 0 |
| FATURA: invented pictures, templates not seen | 68 | 81.7% | **94.8%** | 49% | **82%** | 100% | 0 |

Broadcasters by field: supplier 89.2%, number 97.3%, date 94.6%, total 89.2%.

"0 passed wrong" says little here, because nothing passed. After scoring, three safety rules were added (a period, the label of a box or a misread rule is no longer taken for a date or supplier). The scores stayed the same.

**Limits of this test.** One industry. Most of the broadcasters use the same billing program as invoices we had improved on, so it tests new suppliers more than new layouts; FATURA tests layouts, but its documents are invented. The answers were written by one reader. Two of 39 sampled files were contracts and were left out. Where a page shows a cash and a card price, the cash price counted as right.

**Still wrong:** suppliers in stylized logos, one poor scan, cash and card prices. Each goes to a person with a question.

**Separate results.** `python -m evals.external` reports each source on its own. Within a source, suppliers or templates are kept on one side of the split, so no near copy is in both.

## Ways of reading, compared

On sets already opened. "Plain text" is the PDF's text without positions. "Picture" reads a rendered page like a scan.

| | Broadcasters (37) | InvoiceBenchmark (40) | InvoiceParser Pro (32) |
|---|---|---|---|
| **With layout (what we use)** | **92.6%** | **95.5%** | **99.4%** |
| Plain text | 83.1% | 95.0% | 93.8% |

| Smaller sample | Broadcasters (14) | InvoiceParser Pro (10) | Time a document |
|---|---|---|---|
| With layout | 96.4% | 100%, 9 passed | Below 1 s |
| Picture | **98.2%** | 100%, 7 passed | 8 to 23 s |
| With AI | **Not measured** | **Not measured** | Needs a key and an approved sum |

Layout wins or draws against plain text everywhere. Reading the picture was slightly better on 14 broadcaster invoices, by one value, at many times the time; that is too little to act on. Its reading of key values already serves as a second opinion.

## The three wrong passes of 27 December

Every document that passed with a wrong key value was opened and traced:

| Document | Cause | Now |
|---|---|---|
| Invoice | The order number was taken as the invoice number | **Our mistake, fixed.** A number labelled as an order, customer or delivery number is not used as the invoice number |
| Two others | A typing error, and a brand name instead of the printed company name, in the published answers | Not our mistake. They still count as errors where that set is scored |

Then the checks were made stricter: a second look at the page picture for key values, a comparison with data stored inside the PDF, less trust in a lone date and in a supplier name when nothing says which company is the customer, and doubts about every kind of number that could belong to something else.

## First contact: documents nothing had been tuned on

The honest test. Each set was read once by a version that had never seen it, and the result was written down before anything was changed. After that it counts as opened.

| Set | Kind | Documents | Key values right | All key values right | To a person | Passed with a wrong key value |
|---|---|---|---|---|---|---|
| GenerateRealData, second part, after the last change | Digital, English | 200 | **100%** | 100% | 3.5% | 0 of 193 |
| GenerateRealData, first part | Digital, English | 100 | 98.0% | 90% | 18% | 0 of 82 |
| Same publisher | Simulated scans | 30 | 99.3% | 97% | 90% | 0 |
| Same, second part | Simulated scans | 30 | 100% | 100% | 93% | 0 |
| Traps: hidden instructions, decoy totals | Digital | 18 | 98.9% | 83% | 100% | 0 |
| Mustang | German e-invoices | 32 | 90.6% | 62.5% | 94% | **1 of 2** (date; fixed) |
| ZUGFeRD | German and French e-invoices | 25 | 77.4% | 36% | 80% | **1 of 5** (supplier; fixed) |
| invoice2data | Real companies | 11 | 63.0% | 9% | 100% | 0 |
| SROIE | Scanned Malaysian receipts | 60 | 85.6% | 67% | 100% | 0 |
| Portuguese receipts | Photographed, real | 60 | 69.9% | 20% | 100% | 0 |
| CORD | Photographed, total only | 15 | 80% | 80% | 100% | 0 |

The version of 27 December scored 48% on ZUGFeRD and 63% on invoice2data. We knew those totals, not the mistakes, when the changes above were made, so these two rows are slightly less fresh than the others.

**Read this table as:** new layouts start lower and improve once we see them. Expect the same with a customer.

**A test of the comparison.** Dasta publishes 100 e-invoices, 35 of which say something different on the page than in their stored data (number, amount or due date). All 35 were noticed, and none of the other 65 was accused. All 100 went to a person, so this shows only that the comparison works.

## The final version on sets we have seen

Useful to notice damage, not to predict accuracy: we improved the reader with these.

| Set | Documents | Key values right | All key values right | To a person | Passed with a wrong key value |
|---|---|---|---|---|---|
| InvoiceParser Pro | 74 | 97.0% | 89% | 34% | 0 |
| InvoiceBenchmark | 73 | 96.2% | 81% | 86% | 0 |
| ZUGFeRD | 25 | 84.7% | 48% | 60% | 0 |
| Mustang | 32 | 98.8% | 97% | 91% | 0 |
| invoice2data (real companies) | 11 | 74.1% | 27% | 100% | 0 |
| Broadcasters (real companies) | 37 | 92.6% | 78% | 100% | 0 |
| FATURA | 68 | 94.8% | 82% | 100% | 0 |
| Sparrow | 50 | 98.4% | 94% | 10% | 1: a typing error in its published answer |
| Traps | 18 | 98.9% | 83% | 89% | 0 |
| GenerateRealData | 300 | 100% | 100% | 1% and 3.5% | 0 |

Repeated on 28 December with the final version. In four Mustang documents another value (not a key value) was wrong although they passed.

**Line items:** all right on GenerateRealData; precision 100%, recall 98% on InvoiceParser Pro; 81% and 60% on InvoiceBenchmark, whose answers are net where the page prints gross amounts.

**The price of the stricter checks:** more documents go to a person on unusual layouts (InvoiceBenchmark 81% to 86%). On ordinary digital invoices review fell to a few in a hundred.

## Our own invented documents

A fresh draw nobody had looked at: 80 digital and 80 scanned. All key values right in both, none passed with a wrong value, 25% of the digital and 51% of the scanned ones sent to a person. We made these documents and the rules, so do not quote this.

## Time and cost

| | Digital PDF | Scanned page |
|---|---|---|
| Time, alone on the machine | 0.2 s | 2 s |
| Time in the tests, four or five at once | 0.5 to 1.5 s | 5 to 11 s |
| Processor-seconds | 0.37 (was 0.02 before the second look) | 4.0 |
| Reading many at once, in containers | 123 a minute with one scan in six | |
| Computing cost, assuming a rented core three times slower | Below $0.0001 | Below $0.0001 |
| Fee to an outside AI | None | None |

## Where the documents come from

They are downloaded to `backend/data/corpora`, which Git ignores. We do not redistribute them.

**What a fresh clone can repeat:** everything invented (`python -m evals.benchmark`, `python -m evals.sample`, the tests) and the sets that are downloaded. The broadcaster figures cannot be repeated from the repository alone, because their answers describe real invoices and stay on the computer that measured them. `tests/test_external_sets.py` runs the same scoring with invented invoices. To measure your own, use `make pilot`.

| Set | Source | License as published | Limits |
|---|---|---|---|
| SROIE | `jsdnrs/ICDAR2019-SROIE` (Hugging Face), from ICDAR 2019 | CC BY 4.0 | Receipts only |
| CORD | `naver-clova-ix/cord-v2`, NAVER CLOVA | CC BY 4.0 | Shop names are blurred |
| Portuguese receipts | Zenodo 6371710 and 7213544, Cruz and Castelli | CC BY 4.0 | Some answers are brand names, not what is printed |
| Sparrow | `katanaml-org/invoices-donut-data-v1` | MIT | One layout; at least one typing error in its answers |
| InvoiceParser Pro | `drew-ipp/invoice-extraction-benchmark` | CC BY 4.0 | Made by a competitor, who reports 98.7% of key fields right |
| InvoiceBenchmark | `jngb-labs/InvoiceBenchmark` | MIT | Synthetic |
| Northwind | `AyoubChLin/northwind_PurchaseOrders` | Apache-2.0 | One layout |
| GenerateRealData | `GenerateRealData/scanned-invoices-ocr` | CC BY 4.0 | Invented; eight layouts; American |
| Dasta | `Dasta-GmbH/e-invoice-consistency-100` | CC BY 4.0 | Invented; one purpose |
| Traps | `lazz3737/invoice-crash-bench-free-18` | MIT | Invented; 18 documents |
| ZUGFeRD | `github.com/ZUGFeRD/corpus` | Apache-2.0 | Official examples and samples from software makers |
| Mustang | `github.com/ZUGFeRD/mustangproject` | Apache-2.0 | Examples for programmers |
| FATURA | FATURA2, Zenodo | CC BY 4.0 | Invented pictures |
| Broadcasters | Public files of the FCC, listed in Google's VRDU | **No license given with the list.** Public records. The invoices themselves are only on the computer that measures and are not in the repository. The right answers for them are not in the repository either; they are kept in `backend/data/answers` | One industry |
| invoice2data | `github.com/invoice-x/invoice2data` | MIT | 11 documents |

Licenses are as the publishers state them; we did not check their right to publish. No customer document was used.

**The split.** Three parts: `dev` for improving, `opened` for sets already used once as a test, `heldout` for documents not yet scored. The program refuses to list single held-out documents, and divides by supplier or original, so no near copy is on both sides. **Every set has now been scored once.** The next honest test needs new documents: yours.

**Known weak spots:** supplier names in logos, layouts where the supplier stands beside the customer, languages other than English, handwriting, creased or dark photographs.

```bash
cd backend && pip install -r evals/requirements.txt
```
```bash
python -m evals.external fetch
```
```bash
python -m evals.external run --split opened --sets ipp,ib,zugferd,mustang --n 1000
```
