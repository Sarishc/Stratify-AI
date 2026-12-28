import type { Metadata } from "next";
import { Legal } from "@/components/legal";
export const metadata: Metadata = { title: "Terms of service (draft)", robots: { index: false } };
export default function Terms() {
  return (<Legal title="Terms of service">
    <h2>The agreement</h2><p>These terms are between you, the business that opens an account, and [legal entity]. By using Stratify AI you accept them on behalf of that business.</p>
    <h2>What the service does</h2><p>Stratify reads financial documents, checks them, and lets you review, approve and export the result. It does not make payments, file taxes, or give accounting, tax or legal advice.</p>
    <h2>You check the results</h2><p>Automatic reading makes mistakes. You are responsible for reviewing values before relying on them. A document marked &quot;ready to approve&quot; has passed our checks; it is not guaranteed to be correct.</p>
    <h2>Your data</h2><p>Your documents remain yours. You allow us to process them only to provide the service. You confirm that you may upload them.</p>
    <h2>Acceptable use</h2><p>Do not upload malicious files, try to reach other customers&apos; data, resell access without agreement, or overload the service.</p>
    <h2>Plans and payment</h2><p>Paid plans are billed in advance, monthly or yearly, and renew until cancelled. Uploads stop at the monthly limit; there are no overage charges. Cancelling takes effect at the end of the paid period. [Refund policy.]</p>
    <h2>Availability</h2><p>[Service level, if any.] We may change features, and will give notice before removing one you rely on.</p>
    <h2>Liability</h2><p>[Limits of liability and warranty disclaimer, to be drafted by counsel for the governing law.]</p>
    <h2>Ending</h2><p>You can delete your organization at any time. We may suspend accounts that break these terms. You can export your data before closing.</p>
    <h2>Law</h2><p>[Governing law and courts.]</p>
  </Legal>);
}
