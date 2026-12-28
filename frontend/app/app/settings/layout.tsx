"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useSession } from "@/components/session";
import { cx } from "@/components/ui";
import type { Role } from "@/lib/api";

const TABS: [string, string, Role][] = [["organization", "Organization", "viewer"], ["members", "People", "viewer"], ["fields", "Custom fields", "viewer"], ["accounting", "Accounting", "admin"], ["integrations", "API and webhooks", "admin"], ["billing", "Billing", "viewer"], ["activity", "Activity log", "admin"], ["account", "Your account", "viewer"]];

export default function SettingsLayout({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { allow } = useSession();
  return (
    <>
      <nav aria-label="Settings" className="mb-8 flex gap-1 overflow-x-auto border-b-2 border-ink">
        {TABS.filter(([, , r]) => allow(r)).map(([slug, label]) => { const on = path.endsWith(slug); return <Link key={slug} href={`/app/settings/${slug}`} aria-current={on ? "page" : undefined} className={cx("flex min-h-11 items-center whitespace-nowrap rounded-t-sm px-3.5", on ? "bg-ink font-semibold text-white" : "hover:bg-paper")}>{label}</Link>; })}
      </nav>
      <div className="max-w-4xl">{children}</div>
    </>
  );
}
