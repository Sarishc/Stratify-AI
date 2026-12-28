import type { Metadata } from "next";
import { Legal } from "@/components/legal";
export const metadata: Metadata = { title: "Privacy policy (draft)", robots: { index: false } };
export default function Privacy() {
  return (<Legal title="Privacy policy">
    <h2>Who we are</h2><p>[Legal entity name and address] runs Stratify AI. Contact: [privacy email].</p>
    <h2>Two roles</h2><p>For your account details we decide how the data is used. For the documents you upload we act only on your instructions, as your processor.</p>
    <h2>What we hold</h2><ul><li><strong>Account:</strong> name, email, a hashed password, roles, and the date of sign-ups and sessions with IP address and browser type.</li><li><strong>Documents:</strong> the files you upload, the values read from them, corrections and comments. They can contain personal data of your vendors and customers.</li><li><strong>Activity:</strong> who did what and when.</li><li><strong>Payment:</strong> handled by Stripe. We keep a customer number and plan status, never card details.</li></ul>
    <h2>What we do with it</h2><p>Provide the service, keep it secure, send necessary emails, and bill you. We do not sell data, show advertising, or train models on your documents.</p>
    <h2>Who else receives it</h2><ul><li>[Hosting provider and region]</li><li>[Email delivery provider]</li><li>Stripe, for payment</li><li>The AI provider named in your settings, only if an administrator of your organization turns on the second reading by AI. It then receives the text of your documents.</li><li>QuickBooks (Intuit), Xero or Google, only if an administrator connects your account there. It then receives the values of approved documents.</li></ul>
    <h2>How long</h2><p>Documents stay until you delete them, your retention period ends, or the organization is deleted. Backups expire after [30] days.</p>
    <h2>Your rights</h2><p>Depending on where you live, you can ask for access, correction, deletion or a copy. You can do most of this yourself in the product. If your data is in a document uploaded by one of our customers, ask them first; we will help them answer.</p>
    <h2>Cookies</h2><p>One cookie keeps you signed in. There are no tracking or advertising cookies.</p>
    <h2>Transfers and changes</h2><p>[International transfer basis.] We will tell account owners by email before important changes.</p>
  </Legal>);
}
