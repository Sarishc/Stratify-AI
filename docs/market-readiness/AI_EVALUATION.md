# Reading with AI: what was checked, and what was not

**No real model has read a document for this project.** Every request so far went to a stand-in on this machine, so nothing here says how well a model reads. The measurement is ready to run; it needs a key and a sum you approve (`OWNER_ACTIONS.md`, item 3).

## Which models

From Anthropic's own documentation, read on 28 December 2026. Prices are US dollars per million tokens, input and output.

| Model | Price | Keeps requests 30 days? | For this job |
|---|---|---|---|
| `claude-haiku-5-5` | 0.10 / 0.50 | Not required | Described by Anthropic for high-volume extraction. Test this one first |
| `claude-sonnet-5-6` | 2 / 10 | Not required | If Haiku is not accurate enough |
| `claude-opus-5-6` | 4 / 20 | **Required** | The default in the settings until a measurement says otherwise |
| `claude-opus-5-5` | 4 / 20 | Not required | For an account with zero data retention |

"Not required" does not mean nothing is kept: that depends on the agreement with Anthropic. Sources: [models](https://platform.claude.com/docs/en/models/overview), [retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention). Any service with an OpenAI-style address that honours a JSON schema also works, including a model on your own machine.

## Three ways to read, compared

| | Own reader only (now) | AI only | Both |
|---|---|---|---|
| Accuracy on fresh digital invoices | 100% on 200 invented, 92.6% on 37 real | Not measured | Not measured |
| Cost of a document | Processor time only | Estimated: $0.0008 Haiku, $0.018 Sonnet, $0.036 Opus | The same, only for documents that are asked about |
| Document text leaves the server | No | Yes | Yes, for those documents |
| Invented values possible | No | Discarded: a value must be found on the page | Discarded |

The estimates assume 3.5 characters a token and answers of 1,500 tokens, for the made-up invoices of the test sets (about 2,100 characters with the instructions).

**Recommendation:** stay with the built-in reader for ordinary digital invoices, where it leaves little to gain. Real invoices with unusual layouts are now the best reason to measure AI. If you try AI, try it on scans and unusual layouts, where most documents now go to a person.

## The rules in the software

- **Asked only when it can help.** `AI_WHEN=unsure` (the default) asks about a document only if the built-in reader would send it to a person.
- **Nobody else is asked.** Without `AI_FALLBACK_MODEL` the request names one model and no fallback. An answer from any other model is thrown away. Before 28 December 2026 Anthropic could answer with another of its models when the first declined; that is off.
- **Consent names company and model.** An administrator agrees to exactly those. If either changes, nothing is sent until an administrator agrees again.
- **A limit for each organization**, up to the operator's ceiling. The most a request can cost is set aside before it is sent, so documents read at the same time cannot overspend together.
- **Failures are visible.** The document says so and goes to a person, "Read again" tries once more, and the operator gets an email.
- **The document is data.** The model has no tools and fills a fixed form. A value that is not printed on the page is dropped, and a disagreement goes to a person.

## Run the measurement

Only invented documents are used. Without `--spend-up-to` nothing is sent.

```bash
cd backend && python -m evals.external fetch
```
```bash
python -m evals.ai_compare --model claude-haiku-5-5
```
```bash
python -m evals.ai_compare --model claude-haiku-5-5 --spend-up-to 0.50 --json haiku.json
```

It prints, for the built-in reader, the model alone and both together: key values right, documents entirely right, share sent to a person, passed but wrong, median time and cost. All three models on the full 93 documents are estimated at about $5 together.
