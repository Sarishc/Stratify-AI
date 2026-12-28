# Onboarding and support

Help articles for customers are in the application at `/help` (source: `frontend/lib/help.tsx`).

## A customer's first week

| When | Customer | We |
|---|---|---|
| Minute 5 | Confirms email, names the organization, uploads 3 documents | Nothing; the application guides it |
| Day 1 | Reviews 10 documents, sees one doubt explained | Write if no document was uploaded within 24 hours |
| Day 2 | Exports, and imports into the accounting software | Offer 15 minutes to match the columns once |
| Day 5 | Invites a colleague | Ask what was annoying |
| Day 12 | Trial ends in two days | Show measured use: documents, share approved without a change |

**Active** means 20 documents approved and one export within 14 days. Without the export the customer has not received the value.

Signs of leaving: no upload for 10 days, more than half of documents need corrections, exports stop.

## Support

One address, answered on working days within one day during the pilot. Messages from the contact form go to `CONTACT_EMAIL`. If that is empty they are only stored in the `contact_requests` table.

| Message | First check | Answer |
|---|---|---|
| "It read a wrong value" | Document id. Was it marked doubtful? | Correct it in review. If it was **not** marked, treat it as urgent |
| "Upload refused" | The reason shown | Password, 20 MB, 50 pages or file type; each message says what to do |
| "Stuck on waiting" | `docker compose ps`, `jobs_waiting` | Interrupted documents restart by themselves within 15 minutes |
| "No email arrived" | Mail provider's log | Resend from the sign-in page; check spam |
| "Webhook doesn't arrive" | Settings, deliveries | The response code is listed there, and a test can be sent. After five retries an event is given up |
| "Delete everything" | Is the person an owner? | Owner: Settings, Organization: download everything first, then delete. It is immediate; backups expire after 30 days |
| "Charged wrongly" | Stripe dashboard | Never ask for card details. A refund is the owner's decision |

**Urgent, stop other work:** someone sees another customer's data, a wrong value passed as ready without a warning, data lost. For the first: take the service offline, keep the logs, inform the affected customers. Legal deadlines may apply, so have a lawyer's number ready.

Never ask for a password, and never open a customer's document without their permission in that conversation. There is no way to sign in as a customer, by design.
