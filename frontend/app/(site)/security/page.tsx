import type { Metadata } from "next";
import { PageTitle } from "@/components/site";

export const metadata: Metadata = { title: "Security" };

export default function Security() {
  return (
    <>
      <PageTitle title="How your documents are protected">What is built in, and what we have not done yet.</PageTitle>
      <article className="prose mx-auto px-5 py-10 md:ml-[max(1.25rem,calc((100vw-72rem)/2+1.25rem))]">
        <h2>Separation between customers</h2>
        <p>Every record belongs to one organization. The application checks this on each request, and the database enforces it again with its own rules, so a mistake in one layer does not expose another customer&apos;s data.</p>
        <h2>Signing in</h2>
        <p>You can protect your account with a second step, a code from an app on your phone. An organization can require it from everyone.</p>
        <h2>Files and secrets</h2>
        <p>Uploaded files are encrypted before they are written to storage. Passwords are stored as Argon2 hashes, and session cookies and API keys as one-way digests. Traffic uses HTTPS.</p>
        <p>Files are identified by their contents, not their name. Pages are shown to you as images drawn on our servers, so anything active inside a PDF never runs in your browser.</p>
        <h2>Who did what</h2>
        <p>Uploads, corrections, approvals, downloads, exports, role changes and deletions are written to an activity log that the application itself has no permission to change.</p>
        <h2>AI and your documents</h2>
        <p>Stratify reads documents with its own software, on its own servers. An optional second reading by an outside AI provider is off. It runs only if an administrator of your organization turns it on, and the setting says exactly what is sent and to whom.</p>
        <p>Text inside a document is never treated as an instruction. An AI suggestion that cannot be found on the page is thrown away.</p>
        <h2>Leaving</h2>
        <p>You can export your records at any time, set a retention period after which documents are deleted, delete single documents, or delete the whole organization.</p>
        <h2>What we have not done yet</h2>
        <p>Stratify holds no security certification. We have not completed a SOC 2 audit or an independent penetration test. If you need these before starting, <a href="/contact">tell us</a>.</p>
      </article>
    </>
  );
}
