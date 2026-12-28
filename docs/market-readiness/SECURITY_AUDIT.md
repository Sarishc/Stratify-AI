# Security review

Scope: the code in this repository, reviewed and tested by its author. **This is not an independent penetration test,** and no compliance (SOC 2, GDPR, CCPA) is claimed.

## Needs the owner

| Finding | Severity | Action |
|---|---|---|
| `frontend/.env` with a JWT secret, an encryption key and a weak database password in **public** Git history (`e5636259`) | High if ever used | Follow [CREDENTIAL_REMEDIATION.md](CREDENTIAL_REMEDIATION.md). This version refuses to start with the published key. Decide whether to rewrite history |
| Pillow 13.0.0, [CVE-2026-137940](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9), rated moderate, no fixed version published | **Cannot be reached here** | Nothing to do now. The fault is in `ImageMath`, with a crafted TIFF; see below. When 13.1.0 appears, update and remove the exception in `ci.yml` |

Frontend dependencies: 0 advisories on 27 December 2026.

## Original problems and what replaced them

| Problem | Now | Test |
|---|---|---|
| Default JWT secret in code accepted | Random server-side sessions, stored hashed. Unsafe settings stop production from starting | `test_unsafe_configuration_does_not_start` |
| Contact requests readable by anyone | Write-only | `test_contact_requests_cannot_be_read_back` |
| Client-declared file type, no limits | Content check, size, page and pixel limits, macros refused | `test_bad_files_…`, `test_oversized_image_…` |
| Billing for a customer id chosen by the caller | Customer and price come from the server | `test_checkout_uses_our_price_and_customer` |
| SQL built from strings | Bound parameters only | |

## Threats

| Threat | Control | Test |
|---|---|---|
| Reading another customer's data | Membership check, organization filter, row security; every object route is tried with another tenant's id | `test_every_object_route_hides_other_tenants` and 8 more |
| Raising one's own role | Ranks; only owners make owners; last owner protected | `test_admin_cannot_escalate` |
| Password guessing | Argon2, limits per address and account | `test_login_is_rate_limited` |
| Stolen password | Two-factor sign-in, which an organization can require. Codes work once, a password reset does not skip it, and turning it off needs a code | `test_two_factor` (10 tests), `two-factor.spec` |
| A new credential committed by mistake | gitleaks before a commit (`make hooks`), on demand (`make secrets`) and in CI | Hook shown to refuse a made-up key |
| Finding out who has an account | Same answer either way | `test_registration_does_not_reveal_accounts` |
| Cross-site requests | SameSite cookie, required header, origin check | `test_state_change_needs_same_origin_header` |
| Script injection | React escaping, nonce-based content policy, originals only as downloads | `failures.spec` (hostile document) |
| Requests to internal addresses through webhooks | Private ranges refused at the moment of connection, redirects not followed | `test_private_destinations_are_refused`, `test_dns_rebinding…` |
| Instructions hidden in a document | Rules treat text as data. The AI has no tools, and its values must exist on the page | `test_instructions_inside_a_document_are_only_text` |
| Formulas in exports | Neutralized | `test_exports_…` |
| Forged or repeated payment events | Signature, age, live-mode check, event ids recorded | `test_billing` |
| Stolen disk or bucket | Files, page pictures, webhook secrets, two-factor secrets and accounting permissions encrypted by the application | `test_stored_file_is_encrypted` |
| Sensitive data in logs | Filter drops known names; errors never echo input | `test_logs_drop_sensitive_values` |
| Someone else's accounting account attached to an organization, or the reverse | The sign-in answer is accepted once, within 10 minutes, and only from the same person, organization and provider that started it | `test_accounting` |
| A bill booked twice, or money moved | Looks first, repeats under the same key, one sender at a time. No code pays, approves, changes or deletes | `test_accounting` |
| Paying twice, or losing a paid plan | Stripe is asked before a new checkout, after paying and four times a day; older open checkouts are closed | `test_nobody_buys_twice`, `test_a_lost_message_is_corrected` |
| Rewriting history | The app's role cannot change audit events | `test_audit_trail_cannot_be_rewritten` |

Containers run without root or capabilities, with a read-only file system; the reader also has memory and process ceilings. Only the front proxy has a port.

## Found and fixed while testing

- Two people opening documents at the same moment could crash the API (PDFium is not thread-safe). Found by the load test.
- Configuration errors printed their input, which can contain secrets.
- Repeated Stripe events were applied again.
- An upload saved during a queue outage was reported to the customer as failed.
- A page packed with 44,000 characters took over a minute to read, so one customer could hold up everyone's queue. Pages are now limited to 15,000 characters, and a slow step was rewritten (28 December).
- A failed database statement wrote the row's values to the log. Values and PostgreSQL's DETAIL lines are now left out (`test_database_errors_do_not_log_the_row`).
- The new scan reader needs about 700 MB per page, so two at once came within 10% of the worker's memory limit. The limit is now 2.5 GB.

## Second review, 27 December 2026

- **Tenant isolation:** every table with an organization has row security, including the two new accounting tables, and every object route is tried with another tenant's id. Three tables stay outside it because they are read before the organization is known: memberships, invitations and API keys. Their secrets are stored hashed, and the queries were read one by one.
- **Sign-in:** two-factor codes work once, are limited, and are asked for after a password reset too.
- **Storage:** files are readable only by the service's user (0600, folders 0700), encrypted before writing; S3 also gets server-side encryption. There are no public or signed file links: every byte goes through a permission check.
- **Encryption:** one key with rotation; `python -m app.admin reencrypt` moves everything to a new key.
- **Administration:** no administrator pages exist. Operator tasks need a shell on the server.
- **Secrets:** none in the current branch; full history holds only the known leak.

## Third review, 28 December 2026

New tests, all passing (`test_hostile_input.py`, 19):

- **Every route with 13 kinds of odd input** (injection text, null bytes, 400-digit numbers, wrong types): about 1,000 requests, no server error.
- **Every changing route as a viewer:** refused. The test walks the route list, so a new route without a permission check fails it.
- **Files made to harm:** a workbook that tries to read `/etc/passwd`, one that unpacks to 400 MB, and 12 pages of text made to be slow.
- **Text the eye cannot see:** a printed page is read a second time as a picture, and a difference goes to a person. Data stored inside electronic invoices is compared with the page too: all 35 deliberate differences in number, amount or due date in a public test set were noticed.
- **18 public trap documents** with instructions to AI readers: none passed without a person.
- **AI:** only the models an administrator agreed to can answer; an answer from any other is thrown away.
- **Secrets:** gitleaks finds none in the files (28 December), and only the known leak in all history.
- **Dependencies:** npm 0 known problems; Python 1, the Pillow one above.

Still the author's own work. Have someone else attack it before real customers' invoices are in it.

## Fourth review, 28 December 2026

**Pillow.** The fault is a division in the module `PIL.ImageMath`, set off through a TIFF. No code of ours or of any installed package loads that module, and uploads are opened only as JPEG or PNG. A test fails if either changes (`test_hostile_input`). Replacing Pillow would bring more risk than it removes.

**A serious fault found and fixed.** A PDF of 3 KB with drawings nested in drawings, or one whose drawing unpacks to 300 MB, kept a reading process busy until its ten-minute limit. Page previews were drawn inside the web server with **no** time limit, one at a time, so one customer could have stopped previews for everyone.

Every uploaded PDF is now opened in a separate process that:

- is ended after 120 seconds of reading or 20 seconds of drawing; the next file is not affected;
- cannot see the database address, keys or any other setting;
- may use at most 2 GB of memory (enforced on Linux).

Tried in the real container: both files are refused when time is up, and the reader stays healthy. Normal reading did not get slower (123 documents a minute, 109 before).

| Attack | Result |
|---|---|
| Picture of 25,000 × 25,000 points | Refused before it is unpacked |
| PNG with 900 MB of hidden text | Refused |
| PDF with a picture of 12,000² or 30,000² points | Survives, below 620 MB |
| PDF that never finishes, or crashes the helper | Refused; the next one is read |
| Page with too much text, workbook bombs | Refused, as before |

**Tenant isolation and sign-in:** all 56 tests on isolation, accounts, two-factor and hostile files pass.

**Logs:** after a full browser run, 96 customer values (names, numbers, addresses, file names) were searched for in 674 lines of log from all containers. None was there, and no secret either.

**Key rotation, rehearsed on running containers:** new key set, old one retired, 55 items re-encrypted, old key removed, all 28 documents opened. The steps are in [CREDENTIAL_REMEDIATION.md](CREDENTIAL_REMEDIATION.md).

## Known gaps

- Extracted values in the database are readable to someone with the database. Use an encrypted disk (deployment step) and encrypted backups.
- No virus scanner. Files are never executed and originals are served only as downloads, but a customer could download another member's infected file.
- No single sign-on. An API key keeps working when an organization requires two-factor sign-in: keys are for machines, and only administrators can make them.
- Someone who loses both phone and recovery codes needs the operator (`python -m app.admin reset-two-factor`), who must check who is asking. The person gets an email about it.
- Alerts come from the installation itself. If the whole machine stops, only an outside monitor notices; none is set up.
- Google and QuickBooks permissions cannot be limited to "add only"; the providers do not offer that.
- Deleted documents remain in backups until those expire.
- S3 storage is implemented but has not been run against a real bucket.

## Privacy position

By default no document leaves the installation. AI reading needs the operator's switch and the opt-in of an administrator of the organization, who is shown the receiving companies and models by name. If either changes, the consent no longer counts. It sends extracted text, not the file, and only for documents the built-in reader is unsure about, and stops at a monthly spending limit, which each organization can lower. No other model is asked unless you name one in `AI_FALLBACK_MODEL`, and customers see its name first. Accounting connections send approved values, not files, to the service the customer chose. The default model keeps data for 30 days at Anthropic; use `AI_MODEL=claude-opus-5-5` for an organization with zero data retention. For GDPR or CCPA work there are deletion, retention, a full export and an audit log; still needed are a lawyer's review, a processor agreement, a sub-processor list and a breach procedure.

**Found and repaired on 28 December 2026:** the text-recognition library (onnxruntime 1.32) connects to `mobile.events.data.microsoft.com` when it is loaded. Its maker says it sends trace events about the software's use; we did not see the content. `ORT_DISABLE_TELEMETRY=1` is now set in the image and in the code, before the library is loaded. The function the library offers for this was tried and is not enough. Checked by reading a picture in a container with a name server that records every question: one name before, none after. `test_platform.py` keeps the setting in place.
