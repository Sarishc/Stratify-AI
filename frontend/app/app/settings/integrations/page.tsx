"use client";
import Link from "next/link";
import { useRef, useState } from "react";
import { useSession } from "@/components/session";
import { Heading } from "@/components/shell";
import { Button, Confirm, Dialog, Failed, FormField, Loading, Notice, useAction, Scroll } from "@/components/ui";
import { api, useApi, type ApiKey, type Delivery, type Endpoint, type NewEndpoint, type NewKey } from "@/lib/api";
import { day, moment } from "@/lib/format";

export default function Integrations() {
  const { org } = useSession();
  return (
    <>
      <Heading title="API and webhooks">Connect Stratify to your own systems. <Link className="link" href="/help/api">Read the guide</Link></Heading>
      {!org.plan.integrations && <Notice tone="query" className="mb-6">The {org.plan.name} plan does not include the API or webhooks. <Link className="link" href="/app/settings/billing">Compare plans</Link></Notice>}
      <Keys enabled={org.plan.integrations} /><Hooks enabled={org.plan.integrations} />
    </>
  );
}

function Secret({ title, value, onClose }: { title: string; value: string; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  return <Dialog title={title} onClose={onClose}><p>Copy it now and keep it somewhere safe. It is not shown again.</p><p className="my-4 select-all break-all bg-paper p-3 font-semibold" data-testid="secret">{value}</p>
    <div className="flex justify-end gap-3"><Button kind="secondary" onClick={() => navigator.clipboard.writeText(value).then(() => setCopied(true), () => setCopied(false))}>{copied ? "Copied" : "Copy"}</Button><Button onClick={onClose}>I have saved it</Button></div></Dialog>;
}

function Keys({ enabled }: { enabled: boolean }) {
  const { data, error, mutate } = useApi<ApiKey[]>("/api-keys");
  const [made, setMade] = useState<string | null>(null);
  const [revoking, setRevoking] = useState<ApiKey | null>(null);
  const form = useRef<HTMLFormElement>(null);
  const add = useAction(async (f: FormData) => { const k = await api<NewKey>("/api-keys", { body: { name: f.get("name"), can_write: f.get("write") === "on" } }); form.current?.reset(); setMade(k.key); await mutate(); });
  return (
    <section><h2 className="display text-xl">API keys</h2>
      {error && <Failed error={error} />}{!data && !error && <Loading what="keys" />}
      {!!data?.length && <Scroll label="API keys" className="mt-2"><table className="data min-w-lg"><thead><tr><th scope="col">Name</th><th scope="col">Starts with</th><th scope="col">Access</th><th scope="col">Last used</th><th><span className="sr-only">Actions</span></th></tr></thead><tbody>{data.map((k) => <tr key={k.id}><td className="font-semibold">{k.name}</td><td>{k.prefix}…</td><td>{k.can_write ? "Read and upload" : "Read only"}</td><td>{k.last_used_at ? day(k.last_used_at) : "Never"}</td><td className="text-right"><button type="button" className="link" onClick={() => setRevoking(k)}>Revoke</button></td></tr>)}</tbody></table></Scroll>}
      <form ref={form} className="mt-4 max-w-xl space-y-3" onSubmit={(e) => { e.preventDefault(); add.submit(new FormData(e.currentTarget)); }}><fieldset disabled={!enabled} className="space-y-3">
        <FormField label="New key name" error={add.fields.name}>{(a) => <input {...a} name="name" required maxLength={80} className="input" placeholder="Accounting sync" />}</FormField>
        <label className="flex items-center gap-2"><input type="checkbox" name="write" className="size-4.5 accent-carbon" />Allow uploading documents</label></fieldset>
        {add.error != null && !add.fields.name && <Failed error={add.error} />}<Button type="submit" busy={add.busy} disabled={!enabled}>Create key</Button></form>
      {made && <Secret title="Your new API key" value={made} onClose={() => setMade(null)} />}
      {revoking && <Confirm title={`Revoke ${revoking.name}?`} action="Revoke" onClose={() => setRevoking(null)} run={async () => { await api(`/api-keys/${revoking.id}`, { method: "DELETE" }); await mutate(); }}><p>Anything using this key stops working at once.</p></Confirm>}
    </section>
  );
}

function Hooks({ enabled }: { enabled: boolean }) {
  const { data, error, mutate } = useApi<Endpoint[]>("/webhooks");
  const [made, setMade] = useState<string | null>(null);
  const [removing, setRemoving] = useState<Endpoint | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const form = useRef<HTMLFormElement>(null);
  const add = useAction(async (f: FormData) => { const e = await api<NewEndpoint>("/webhooks", { body: { url: f.get("url") } }); form.current?.reset(); setMade(e.secret); await mutate(); });
  return (
    <section className="mt-12"><h2 className="display text-xl">Webhooks</h2><p className="mt-1 max-w-xl text-ink-soft">Stratify sends a signed message to your address when a document is read, approved, rejected, reopened or deleted, or cannot be read.</p>
      {error && <Failed error={error} />}{!data && !error && <Loading what="webhooks" />}
      {!!data?.length && <ul className="mt-3 border-t border-rule">{data.map((h) => <li key={h.id} className="border-b border-rule py-3"><div className="flex flex-wrap items-center justify-between gap-3"><span className="break-all font-semibold">{h.url}</span><span className="flex gap-4"><button type="button" className="link" aria-expanded={open === h.id} onClick={() => setOpen(open === h.id ? null : h.id)}>Recent messages</button><button type="button" className="link" onClick={() => setRemoving(h)}>Remove</button></span></div>{open === h.id && <Deliveries id={h.id} />}</li>)}</ul>}
      <form ref={form} className="mt-4 max-w-xl space-y-3" onSubmit={(e) => { e.preventDefault(); add.submit(new FormData(e.currentTarget)); }}>
        <FormField label="New webhook address" hint="Must be a public https address." error={add.fields.url}>{(a) => <input {...a} name="url" type="url" required maxLength={500} disabled={!enabled} className="input" placeholder="https://example.com/stratify" />}</FormField>
        {add.error != null && !add.fields.url && <Failed error={add.error} />}<Button type="submit" busy={add.busy} disabled={!enabled}>Add webhook</Button></form>
      {made && <Secret title="Signing secret" value={made} onClose={() => setMade(null)} />}
      {removing && <Confirm title="Remove this webhook?" action="Remove" onClose={() => setRemoving(null)} run={async () => { await api(`/webhooks/${removing.id}`, { method: "DELETE" }); await mutate(); }}><p className="break-all">{removing.url} gets no further messages.</p></Confirm>}
    </section>
  );
}

function Deliveries({ id }: { id: string }) {
  const { data, error, mutate } = useApi<Delivery[]>(`/webhooks/${id}/deliveries`, { refreshInterval: 4000 });
  const test = useAction(async () => { await api(`/webhooks/${id}/test`, { method: "POST" }); await mutate(); });
  return <div className="mt-3 bg-paper p-3"><Button small kind="secondary" busy={test.busy} onClick={() => test.submit()}>Send a test message</Button>{(error ?? test.error) != null && <Failed error={error ?? test.error} />}
    {data?.length === 0 && <p className="mt-2 text-sm">Nothing sent yet.</p>}
    {!!data?.length && <ul className="mt-2 space-y-1 text-sm">{data.map((d) => <li key={d.id}>{moment(d.created_at)}: {d.event}, <strong>{{ pending: "waiting", delivered: "delivered", failed: "failed" }[d.status]}</strong>{d.response_code ? ` (response ${d.response_code})` : ""}{d.error ? `, ${d.error}` : ""}{d.attempts > 1 ? `, ${d.attempts} tries` : ""}</li>)}</ul>}</div>;
}
