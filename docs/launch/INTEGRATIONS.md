# Integrations

| Way out | State |
|---|---|
| CSV, Excel, JSON | Working and tested |
| REST API with keys (Growth and up) | Working and tested |
| Signed webhooks (Growth and up) | Working; tested against a local receiver, not across the internet |
| QuickBooks Online, Xero, Google Sheets (Growth and up) | Built and tested against local stand-ins. **Not yet tried against the real services**: that needs a developer app for each (below) |
| Snowflake, BigQuery, Redshift, S3 | The original connectors were simulated and were removed. Use the API or files |

## API

Create a key in Settings, API and webhooks. Keys belong to one organization and are read-only or read and upload. Approving always needs a person.

```bash
curl -H "Authorization: Bearer $STRATIFY_KEY" "https://<domain>/api/v1/documents?status=approved&limit=100"
```

Amounts are strings, so no precision is lost. Limit: 120 requests a minute per key; at 429 wait for `Retry-After`. Full reference: [openapi.json](../api/openapi.json).

## Webhooks

The in-app help article shows how to check the signature. Respond with 2xx within 10 seconds; otherwise it is tried again after 1, 5 and 30 minutes, 2 and 12 hours. An event can arrive twice: use its id to ignore repeats. Only public HTTPS addresses are accepted.

## QuickBooks Online, Xero and Google Sheets

Each is hidden until its client id and secret are set. Nobody but you can create the developer accounts, because they need your agreement to each provider's terms. All three cost nothing to try.

| Setting in `.env` | Return address on this machine | On a server |
|---|---|---|
| `QUICKBOOKS_CLIENT_ID`, `_SECRET` | `http://localhost:3000/app/connect/quickbooks` | `https://<domain>/app/connect/quickbooks` |
| `XERO_CLIENT_ID`, `_SECRET` | `http://localhost:3000/app/connect/xero` | `https://<domain>/app/connect/xero` |
| `GOOGLE_CLIENT_ID`, `_SECRET` | `http://localhost:3000/app/connect/google-sheets` | `https://<domain>/app/connect/google-sheets` |

The return address must match to the letter, and begin like `APP_URL`.

**QuickBooks Online.** Sign up at [developer.intuit.com](https://developer.intuit.com); a sandbox company with sample data comes with the account. App dashboard, new app, scope **Accounting** only. Keys and credentials, **Development**: copy the id and secret. Settings, Redirect URIs, Development: add the address. Keep `QUICKBOOKS_SANDBOX=true`. Real companies need the production keys, which Intuit gives after its own questionnaire.

**Xero.** Sign up at [developer.xero.com](https://developer.xero.com), New app, **Web app**, and add the address. In Xero itself, open the **Demo Company** from the organisation menu and pick it when connecting. An app that Xero has not certified can connect 5 organisations on Xero's free tier; the next tier costs 35 AUD a month ([prices](https://developer.xero.com/pricing), read 28 December 2026).

**Google Sheets.** In [console.cloud.google.com](https://console.cloud.google.com) make a project and enable the **Google Sheets API**. OAuth consent screen: External, add yourself as a test user, scope `drive.file`. Credentials, OAuth client, **Web application**, and add the address. While the app is marked "Testing", [Google ends each permission after 7 days](https://support.google.com/cloud/answer/15549945); publish it before a customer connects.

If a step fails, see the table in [SERVICES.md](SERVICES.md#4-quickbooks-online-xero-and-google-sheets).

Then run `make up`, connect the test company under Settings, Integrations, choose an expense account, and let the product check itself:

```bash
docker compose exec api python -m app.accounting_check quickbooks you@example.com
```

(or `xero`, or `google_sheets`; use the email address you sign in with.) It renews the permission, sends invented invoices and a credit note, repeats one as if the answer had been lost, tries a duplicate and a foreign currency, compares each total, and leaves the records for you to look at. **It refuses a real company:** QuickBooks must be in sandbox mode and Xero must be its Demo Company. It passes against the local stand-ins; it has not run against the providers.

### How it behaves

- Sends only approved documents: at once if the customer turns that on, or one by one, or all earlier ones together.
- Creates unpaid bills and supplier credits (QuickBooks), drafts (Xero) or rows (Sheets). There is no code that pays, approves, changes or deletes.
- Compares the total the provider reports with the approved one, and shows any difference.
- Looks for the same supplier and number first, and repeats requests under the same key, so a lost answer does not create a second bill.
- Retries after 1, 5 and 30 minutes, 2 and 12 hours; waits as long as the provider asks; stops at once if the provider refuses, and shows why.
- Keeps permissions encrypted, renews them one worker at a time, and ends them at the provider on disconnect or when the organization is deleted. Every connection, change, sending and failure is in the activity log.

### Check with a test company

After the command above, these remain to be done by hand:

- [ ] Disconnect: does the provider's own list of connected apps no longer show Stratify? Connect again.
- [ ] Take Stratify's permission away at the provider: does the next sending ask to connect again?
- [ ] An invoice with tax in a company outside the United States, with a tax code chosen.
- [ ] A closed period: is the reason shown?
- [ ] Does the **open** link lead to the right bill?

Not covered: receipts (they are usually paid already), purchase orders, customer or project codes, one account per line, attaching the file. Google ends the permission for all of a person's Stratify organizations when one of them disconnects.

Sources: [Intuit bill reference](https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/bill), [Intuit sign-in](https://developer.intuit.com/app/developer/qbo/docs/develop/authentication-and-authorization/oauth-2.0), [Intuit request ids](https://static.developer.intuit.com/output_html/qbo/docs/learn/learn-basic-field-definitions.html), [Xero sign-in](https://developer.xero.com/documentation/guides/oauth2/auth-flow/), [Xero scopes](https://developer.xero.com/documentation/guides/oauth2/scopes/), [Xero idempotency](https://developer.xero.com/documentation/guides/idempotent-requests/idempotency/).
