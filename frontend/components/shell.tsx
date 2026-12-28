"use client";
import { BarChart3, Building2, FileText, HelpCircle, LogOut, MessageCircleQuestion, Scale, Settings, Store } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { day } from "@/lib/format";
import { signOut, useSession } from "./session";
import { cx, Logo } from "./ui";

const NAV = [["/app", "Overview", BarChart3], ["/app/documents", "Documents", FileText], ["/app/vendors", "Vendors", Store], ["/app/ask", "Ask", MessageCircleQuestion], ["/app/value", "Value", Scale], ["/app/settings/organization", "Settings", Settings]] as const;

export function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { me, org, switchOrg } = useSession();
  const active = (href: string) => (href === "/app" ? path === href : path.startsWith(href.includes("settings") ? "/app/settings" : href));
  const { documents_used: used, documents_limit: limit } = org.plan;
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[14.5rem_minmax(0,1fr)]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:bg-white focus:p-3">Skip to content</a>
      <aside className="flex flex-col bg-paper lg:sticky lg:top-0 lg:h-dvh lg:overflow-y-auto">
        <div className="flex items-center justify-between gap-3 px-4 pb-2 pt-4">
          <Link href="/app" className="text-ink"><Logo /></Link>
          <button type="button" onClick={signOut} className="grid size-10 place-items-center rounded-sm hover:bg-paper-deep lg:hidden" aria-label="Sign out"><LogOut size={19} aria-hidden /></button>
        </div>
        {me.organizations.length > 1 ? (
          <label className="flex items-center gap-2 px-4 py-2"><Building2 size={18} aria-hidden className="shrink-0" /><span className="sr-only">Organization</span>
            <select className="input !min-h-9 !py-1 text-sm" value={org.id} onChange={(e) => switchOrg(e.target.value)}>{me.organizations.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select>
          </label>
        ) : <p className="truncate px-4 py-1 text-sm text-ink-soft">{org.name}</p>}
        <nav aria-label="Application" className="flex gap-1 overflow-x-auto px-2 py-2 lg:flex-col">
          {NAV.map(([href, label, Icon]) => (
            <Link key={href} href={href} aria-current={active(href) ? "page" : undefined}
              className={cx("flex min-h-11 items-center gap-2.5 whitespace-nowrap rounded-sm px-3", active(href) ? "bg-ink font-semibold text-white" : "hover:bg-paper-deep")}>
              <Icon size={18} aria-hidden className="hidden sm:block" />{label}
            </Link>
          ))}
        </nav>
        <div className="mt-auto hidden space-y-3 px-4 pb-5 text-sm lg:block">
          <div>
            <p><strong>{used.toLocaleString("en-US")}</strong> of {limit.toLocaleString("en-US")} documents this month</p>
            <div className="mt-1.5 h-1.5 bg-paper-deep" aria-hidden><div className={cx("h-full", used >= limit ? "bg-pencil" : used / limit > 0.8 ? "bg-query" : "bg-tick")} style={{ width: `${Math.min(100, (used / limit) * 100)}%` }} /></div>
            <Link href="/app/settings/billing" className="link mt-1.5 inline-block">{org.plan.name}{org.plan.id === "trial" && org.trial_ends_at ? ` until ${day(org.trial_ends_at)}` : " plan"}</Link>
          </div>
          <Link href="/help" className="flex items-center gap-2 hover:underline"><HelpCircle size={16} aria-hidden />Help</Link>
          <button type="button" onClick={signOut} className="flex items-center gap-2 text-left hover:underline"><LogOut size={16} aria-hidden className="shrink-0" /><span className="break-all">Sign out {me.email}</span></button>
        </div>
      </aside>
      <main id="main" className="min-w-0 px-4 py-6 sm:px-8 sm:py-8">{children}</main>
    </div>
  );
}

export function Heading({ title, children, actions }: { title: string; children?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div><h1 className="display text-3xl">{title}</h1>{children && <div className="mt-1.5 max-w-2xl text-ink-soft">{children}</div>}</div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}
