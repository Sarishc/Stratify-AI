"use client";
import Link from "next/link";
import { useRef, useState } from "react";
import { api, useApi, type Connection, type ConnectionOptions, type Doc, type DocumentSync, type Sync } from "@/lib/api";
import { count, day } from "@/lib/format";
import { useSession } from "./session";
import { Button, Confirm, Failed, FormField, Loading, Notice, Scroll, useAction } from "./ui";

const WHAT: Record<string, string> = {
  quickbooks: "Approved invoices become unpaid bills, and credit notes become supplier credits. QuickBooks has no drafts for bills, so they count in your books straight away.",
  xero: "Approved invoices and credit notes become drafts, for you to check and approve in Xero.",
  google_sheets: "Every approved document becomes a row in a spreadsheet that Stratify makes in your Google Drive. It cannot see your other files.",
};

export function Connections({ enabled }: { enabled: boolean }) {
  const { data, error, mutate } = useApi<Connection[]>("/accounting", { refreshInterval: (d) => (d?.some((c) => c.waiting) ? 5000 : 0) });
  if (error) return <Failed error={error} retry={() => mutate()} />;
  if (!data) return <Loading what="connections" />;
  const shown = data.filter((c) => c.available || c.status !== "none");
  if (!shown.length) return <Notice>No accounting system can be connected on this installation yet. You can still <Link className="link" href="/app/documents">export to Excel or CSV</Link>.</Notice>;
  return <div className="space-y-12">{shown.map((c) => <Provider key={c.provider} c={c} enabled={enabled} refresh={() => mutate()} />)}</div>;
}

function Provider({ c, enabled, refresh }: { c: Connection; enabled: boolean; refresh: () => Promise<unknown> }) {
  const [leaving, setLeaving] = useState(false);
  const [ended, setEnded] = useState<boolean | null>(null);
  const [editing, setEditing] = useState(false);
  const [queued, setQueued] = useState<number | null>(null);
  const path = `/accounting/${c.provider}`;
  const connect = useAction(async () => { location.assign((await api<{ url: string }>("/accounting/connect", { body: { provider: c.provider } })).url); });
  const check = useAction(async () => { await api(`${path}/check`, { method: "POST" }); await refresh(); });
  const auto = useAction(async (on: boolean) => { await api(path, { method: "PATCH", body: { auto_send: on } }); await refresh(); });
  const all = useAction(async () => { setQueued((await api<{ queued: number }>(`${path}/send-approved`, { method: "POST" })).queued); await refresh(); });
  const failure = connect.error ?? check.error ?? auto.error ?? all.error;
  return (
    <section aria-label={c.label}>
      <div className="flex flex-wrap items-baseline justify-between gap-3 border-b border-rule pb-2">
        <h2 className="display text-xl">{c.label}</h2>
        <span className={c.status === "active" ? "font-semibold text-tick" : c.status === "broken" ? "font-semibold text-pencil" : "text-ink-soft"}>{{ none: "Not connected", setup: "Almost ready", active: "Connected", broken: "Needs reconnecting" }[c.status]}</span>
      </div>
      <p className="mt-2 max-w-xl text-ink-soft">{WHAT[c.provider]}</p>
      {failure != null && <div className="mt-3"><Failed error={failure} /></div>}
      {ended !== null && c.status === "none" && <Notice tone={ended ? "success" : "query"} className="mt-3">{ended ? `Disconnected. ${c.label} has confirmed that access has ended.` : `Disconnected here, but ${c.label} did not confirm. Remove Stratify from the connected apps there as well.`}</Notice>}
      {c.status === "none" && <Button className="mt-4" busy={connect.busy} disabled={!enabled} onClick={() => connect.submit()}>Connect {c.label}</Button>}
      {c.status === "broken" && <Notice tone="error" className="mt-3"><p>{c.label} no longer accepts the permission it gave. {c.waiting > 0 && `${count(c.waiting, "document")} will be sent once you reconnect.`}</p><Button small className="mt-2" busy={connect.busy} disabled={!enabled} onClick={() => connect.submit()}>Reconnect</Button></Notice>}
      {c.status === "setup" && <Setup c={c} refresh={refresh} />}
      {c.status === "active" && (<>
        <dl className="mt-4 grid max-w-xl grid-cols-[9rem_1fr] gap-y-1.5"><dt className="text-ink-soft">{c.needs_account ? "Company" : "Spreadsheet"}</dt><dd className="break-words font-semibold">{c.company}</dd>
          {c.needs_account && <><dt className="text-ink-soft">Cost account</dt><dd>{c.account}</dd><dt className="text-ink-soft">Tax</dt><dd>{c.tax ?? "Added as its own line"}</dd></>}</dl>
        <label className="mt-4 flex items-start gap-2"><input type="checkbox" className="mt-1 size-4.5 accent-carbon" checked={auto.busy ? !c.auto_send : c.auto_send} disabled={auto.busy || !enabled} onChange={(e) => auto.submit(e.target.checked)} /><span>Send each document as soon as it is approved</span></label>
        {editing && <Setup c={c} refresh={async () => { await refresh(); setEditing(false); }} />}
        <div className="mt-4 flex flex-wrap gap-3">
          <Button small kind="secondary" busy={all.busy} disabled={!enabled} onClick={() => all.submit()}>Send earlier approved documents</Button>
          {c.needs_account && !editing && <Button small kind="secondary" onClick={() => setEditing(true)}>Change account or tax</Button>}
          <Button small kind="secondary" busy={check.busy} onClick={() => check.submit()}>Check the connection</Button></div>
        {queued !== null && (queued === 0 || c.waiting > 0) && <p role="status" className="mt-2">{queued ? `${count(queued, "document")} on the way.` : "Nothing is waiting: every approved document was already sent."}</p>}
        {(c.sent + c.waiting + c.failed > 0) && <Sent c={c} />}</>)}
      {c.status !== "none" && <Button small kind="quiet" className="mt-3 -ml-3" onClick={() => setLeaving(true)}>Disconnect</Button>}
      {leaving && <Confirm title={`Disconnect ${c.label}?`} action="Disconnect" onClose={() => setLeaving(false)} run={async () => { setEnded((await api<{ confirmed: boolean }>(path, { method: "DELETE" })).confirmed); await refresh(); }}><p>Stratify stops sending and forgets its permission. Everything already in {c.label} stays there.</p></Confirm>}
    </section>
  );
}

function Setup({ c, refresh }: { c: Connection; refresh: () => Promise<unknown> }) {
  const choosing = c.companies.length > 0;
  const { data, error, mutate } = useApi<ConnectionOptions>(choosing ? null : `/accounting/${c.provider}/options`, { revalidateOnFocus: false, onError: () => void refresh() });
  const save = useAction(async (f: FormData) => { await api(`/accounting/${c.provider}`, { method: "PATCH", body: Object.fromEntries(f) }); await refresh(); });
  if (error) return <div className="mt-3"><Failed error={error} retry={() => mutate()} /></div>;
  if (!choosing && !data) return <Loading what="accounts" />;
  const pick = (label: string, name: string, list: { id: string; name: string }[], none?: string, chosen?: string | null, hint?: string) => (
    <FormField label={label} hint={hint}>{(a) => <select {...a} name={name} required={!none} className="input" defaultValue={list.find((o) => o.name === chosen)?.id ?? ""}><option value="">{none ?? "Choose one"}</option>{list.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select>}</FormField>);
  return (
    <form className="mt-4 max-w-xl space-y-4 bg-paper p-4" onSubmit={(e) => { e.preventDefault(); save.submit(new FormData(e.currentTarget)); }}>
      {choosing ? pick("Which organisation?", "company_id", c.companies) : <>
        {pick("Cost account", "account_id", data!.accounts, undefined, c.account, "Every line is booked here. You can move it afterwards.")}
        {data!.taxes.length > 0 && pick("Tax code", "tax_id", data!.taxes, "None: add the tax as its own line", c.tax, "Used for the tax printed on the document. Choose one if you reclaim it.")}</>}
      {save.error != null && <Failed error={save.error} />}
      <Button type="submit" busy={save.busy}>{choosing ? "Continue" : "Save"}</Button>
    </form>
  );
}

const STATE = { pending: "Waiting", sent: "Sent", failed: "Not sent" };

function Sent({ c }: { c: Connection }) {
  const { data, error } = useApi<Sync[]>(`/accounting/${c.provider}/documents`, { refreshInterval: c.waiting ? 5000 : 0 });
  if (error) return <Failed error={error} />;
  return <div className="mt-6"><h3 className="font-bold">{count(c.sent, "document")} sent{c.waiting > 0 && `, ${c.waiting} waiting`}{c.failed > 0 && `, ${c.failed} not sent`}</h3>
    {!!data?.length && <Scroll label={`Documents for ${c.label}`} className="mt-2"><table className="data min-w-lg"><thead><tr><th scope="col">Document</th><th scope="col">Status</th><th scope="col">Note</th><th scope="col">Date</th></tr></thead><tbody>{data.map((s) => <tr key={s.document_id}><td><Link className="link" href={`/app/documents/${s.document_id}`}>{s.document}</Link></td><td className={s.status === "failed" ? "font-semibold text-pencil" : ""}>{STATE[s.status]}</td><td className="break-words">{s.message}</td><td className="whitespace-nowrap">{day(s.sent_at ?? s.created_at)}</td></tr>)}</tbody></table></Scroll>}</div>;
}

/** On an approved document: where it went, and a way to send it or try again. */
export function DocumentAccounting({ doc }: { doc: Doc }) {
  const { allow } = useSession();
  const { data, error, mutate } = useApi<DocumentSync[]>(`/documents/${doc.id}/accounting`, { refreshInterval: (d) => (d?.some((s) => s.status === "pending") ? 4000 : 0) });
  const send = useAction(async (provider: string) => { await mutate(await api<DocumentSync[]>(`/documents/${doc.id}/accounting`, { body: { provider } }), { revalidate: false }); });
  const shown = data?.filter((s) => s.status !== "none" || doc.status === "approved");
  if (error) return <Failed error={error} />;
  if (!shown?.length) return null;
  return (
    <section aria-labelledby="accounting"><h2 id="accounting" className="mb-2 text-lg font-bold">Accounting</h2>
      <ul className="border-t border-rule">{shown.map((s) => (
        <li key={s.provider} className="border-b border-rule py-2.5"><div className="flex flex-wrap items-center justify-between gap-3">
          <span><strong>{s.label}</strong>: {{ none: "not sent", pending: "waiting to be sent", sent: "sent", failed: "not sent" }[s.status]}{s.url && <> (<a className="link" href={s.url} target="_blank" rel="noreferrer">open</a>)</>}</span>
          {["none", "failed"].includes(s.status) && doc.status === "approved" && allow("reviewer") && <Button small kind="secondary" busy={send.busy} onClick={() => send.submit(s.provider)}>{s.status === "failed" ? "Try again" : `Send to ${s.label}`}</Button>}</div>
          {s.message && <p className="mt-1 break-words text-sm">{s.message}</p>}
          {s.changed && <p className="mt-1 text-sm font-semibold text-query">This document was reopened after it was sent. Make any change in {s.label} too.</p>}</li>))}</ul>
      {send.error != null && <Failed error={send.error} />}
    </section>
  );
}

/** The page the provider sends people back to. The code works once, so it is used once and removed from the address. */
export function useFinish(provider: string, done: () => void) {
  const used = useRef(false);
  const finish = useAction(async () => {
    const q = new URLSearchParams(location.search);
    history.replaceState(null, "", location.pathname);
    if (!q.get("code") || !q.get("state")) throw new Error("declined");
    await api("/accounting/finish", { body: { provider, code: q.get("code"), state: q.get("state"), company: q.get("realmId") } });
    done();
  });
  return { ...finish, start: () => { if (!used.current) { used.current = true; finish.submit(); } } };
}
