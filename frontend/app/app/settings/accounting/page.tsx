"use client";
import Link from "next/link";
import { Connections } from "@/components/accounting";
import { useSession } from "@/components/session";
import { Heading } from "@/components/shell";
import { Notice } from "@/components/ui";

export default function Accounting() {
  const { org } = useSession();
  return (
    <>
      <Heading title="Accounting">Send approved documents to the system you already use. Stratify never pays anyone. <Link className="link" href="/help/accounting">How it works</Link></Heading>
      {!org.plan.integrations && <Notice tone="query" className="mb-6">The {org.plan.name} plan does not include accounting connections. <Link className="link" href="/app/settings/billing">Compare plans</Link></Notice>}
      <Connections enabled={org.plan.integrations} />
    </>
  );
}
