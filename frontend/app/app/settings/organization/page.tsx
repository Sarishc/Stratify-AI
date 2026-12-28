"use client";
import { useState } from "react";
import { useSession } from "@/components/session";
import { Heading } from "@/components/shell";
import { CodeInput } from "@/components/two-factor";
import { Button, Dialog, Failed, FormField, Notice, useAction } from "@/components/ui";
import { api, apiUrl, type Me, type Org, setOrg } from "@/lib/api";
import { amount, moment, plain } from "@/lib/format";

export default function Organization() {
  const { org, allow, refresh } = useSession();
  const [dialog, setDialog] = useState<"delete" | "new" | "ai" | null>(null);
  const admin = allow("admin");
  const patch = async (body: Partial<Org>) => { await api("/organization", { method: "PATCH", body }); await refresh(); };
  const save = useAction((f: FormData) => patch({
    name: String(f.get("name")), retention_days: f.get("retention") ? Number(f.get("retention")) : null,
    review_threshold: (Number(f.get("threshold")) / 100).toFixed(2), minutes_saved_per_doc: String(f.get("minutes")) }));
  const twoFactor = useAction((on: boolean) => patch({ require_two_factor: on }));
  const recipients = org.ai_recipients.map((r) => `${r.name} (${r.model})`).join(", or if that fails to ");
  const limit = useAction((f: FormData) => patch({ ai_monthly_limit_usd: String(f.get("limit")) } as Partial<Org>));
  const ai = useAction((on: boolean) => patch({ ai_processing_enabled: on }));
  return (
    <>
      <Heading title="Organization" />
      <form className="max-w-xl space-y-6" onSubmit={(e) => { e.preventDefault(); save.submit(new FormData(e.currentTarget)); }}>
        <fieldset disabled={!admin} className="space-y-6">
          <FormField label="Name" error={save.fields.name}>{(a) => <input {...a} name="name" required maxLength={120} defaultValue={org.name} className="input" />}</FormField>
          <FormField label="Send to review below" hint="A value Stratify is less sure of than this sends the document to review." error={save.fields.review_threshold}>{(a) => <select {...a} name="threshold" className="input !w-auto" defaultValue={String(Math.max(85, Math.round(Number(org.review_threshold) * 100)))}>{[...new Set([Math.max(85, Math.round(Number(org.review_threshold) * 100)), 85, 90, 95])].sort((x, y) => x - y).map((v) => <option key={v} value={v}>{v}%</option>)}</select>}</FormField>
          <FormField label="Delete documents automatically" hint="Counted from upload. Files, values and history are removed for good. Export what you need first." error={save.fields.retention_days}>{(a) => <select {...a} name="retention" className="input !w-auto" defaultValue={org.retention_days ?? ""}><option value="">Keep until deleted by hand</option>{[...new Set([org.retention_days, 30, 90, 365, 1095, 2555])].filter((v): v is number => !!v).sort((x, y) => x - y).map((v) => <option key={v} value={v}>{v % 365 === 0 ? `After ${v / 365} ${v === 365 ? "year" : "years"}` : `After ${v} days`}</option>)}</select>}</FormField>
          <FormField label="Minutes to enter a document by hand" hint="Only used for the estimates in the value report." error={save.fields.minutes_saved_per_doc}>{(a) => <input {...a} name="minutes" type="number" min={0} max={120} step="0.5" required defaultValue={plain(org.minutes_saved_per_doc)} className="input !w-28" />}</FormField>
        </fieldset>
        {save.error != null && !Object.keys(save.fields).length && <Failed error={save.error} />}
        {save.done && <Notice tone="success">Settings saved.</Notice>}
        {admin ? <Button type="submit" busy={save.busy}>Save settings</Button> : <p className="text-ink-soft">Only administrators can change these settings.</p>}
      </form>

      <section className="mt-12 border-t border-rule pt-6"><h2 className="display text-xl">Two-factor sign-in for everyone</h2>
        <p className="mb-3 mt-2 max-w-xl">{org.require_two_factor ? "Required. People without it are asked to set it up before they can see anything in this organization." : "Optional. Each person decides for their own account."}</p>
        {admin && <Button kind="secondary" busy={twoFactor.busy} onClick={() => twoFactor.submit(!org.require_two_factor)}>{org.require_two_factor ? "Make it optional" : "Require it"}</Button>}
        {twoFactor.error != null && <div className="mt-3 max-w-xl"><Failed error={twoFactor.error} /></div>}
      </section>

      <section className="mt-12 border-t border-rule pt-6"><h2 className="display text-xl">Second reading by AI</h2>
        {!org.ai_available ? <p className="mt-2 max-w-xl text-ink-soft">Not available on this installation. Documents are read only by Stratify&apos;s own software and are not sent to any AI provider.</p> : (<>
          {org.ai_consent_needed ? <Notice tone="query" className="mt-3 max-w-xl">The provider has changed since your organization agreed. Nothing is sent until an administrator agrees again.</Notice>
            : <p className="mt-2 max-w-xl">{org.ai_processing_enabled ? <>On since {org.ai_consent_at && moment(org.ai_consent_at)}. The text of {org.ai_when === "always" ? "each new document" : "a new document that Stratify's own reader is unsure about"} is sent to {recipients} to be read a second time.</> : "Off. Documents are read only by Stratify's own software."}</p>}
          {admin && <div className="mt-3 flex gap-3">{(!org.ai_processing_enabled || org.ai_consent_needed) && <Button kind="secondary" busy={ai.busy} onClick={() => setDialog("ai")}>{org.ai_consent_needed ? "Review the change" : "Turn on"}</Button>}
            {org.ai_processing_enabled && <Button kind="secondary" busy={ai.busy} onClick={() => ai.submit(false)}>Turn off</Button>}</div>}
          {ai.error != null && <div className="mt-3"><Failed error={ai.error} /></div>}
          <p className="mt-4 max-w-xl">Used this month: ${amount(org.ai_spent_usd)} of ${amount(org.ai_limit_usd)}. When it is used up, documents are read by Stratify&apos;s own software only, and say so.</p>
          {admin && <form className="mt-3 max-w-xl" onSubmit={(e) => { e.preventDefault(); limit.submit(new FormData(e.currentTarget)); }}>
            <FormField label="Monthly limit in US dollars" hint={`At most $${amount(org.ai_ceiling_usd)} on this installation.`} error={limit.fields.ai_monthly_limit_usd}>{(a) => <input {...a} name="limit" type="number" min={1} max={Number(org.ai_ceiling_usd)} step="0.01" required defaultValue={plain(org.ai_limit_usd)} className="input !w-32" />}</FormField>
            {limit.error != null && !Object.keys(limit.fields).length && <Failed error={limit.error} />}{limit.done && <Notice tone="success">Limit saved.</Notice>}
            <div className="mt-3"><Button type="submit" kind="secondary" busy={limit.busy}>Save limit</Button></div></form>}</>)}
      </section>

      <section className="mt-10 border-t border-rule pt-6"><h2 className="display text-xl">Other organizations</h2><p className="mb-3 mt-2 max-w-xl text-ink-soft">Keep each client or company apart, with its own documents, people and plan.</p><Button kind="secondary" onClick={() => setDialog("new")}>Create another organization</Button></section>
      {allow("owner") && <section className="mt-10 border-t border-rule pt-6"><h2 className="display text-xl">Download everything</h2><p className="mb-3 mt-2 max-w-xl text-ink-soft">One ZIP file with every original document, value, correction, comment and member, and the activity log.</p><a href={apiUrl("/organization/export")} download className="font-semibold text-carbon underline">Download everything</a></section>}
      {allow("owner") && <section className="mt-10 border-t border-rule pt-6"><h2 className="display text-xl">Delete organization</h2><p className="mb-3 mt-2 max-w-xl text-ink-soft">Removes every document, record and member of {org.name}. This cannot be undone.</p><Button kind="danger" onClick={() => setDialog("delete")}>Delete organization</Button></section>}

      {dialog === "ai" && <Dialog title="Send documents to an AI provider?" onClose={() => setDialog(null)}>
        <div className="space-y-3"><p>From now on, the text of {org.ai_when === "always" ? "each invoice, receipt, purchase order and credit note you upload" : "an invoice, receipt, purchase order or credit note that Stratify's own reader is unsure about"} is sent to the service below to be read a second time.{org.ai_recipients.length > 1 && " If the first gives no usable answer, the next one is asked."}</p>
          <ul className="list-disc space-y-1 pl-5">{org.ai_recipients.map((r) => <li key={r.name}><strong>{r.name}</strong> ({r.model}). {r.note}</li>)}</ul>
          <p>No other company or model is used. If that changes, nothing is sent until an administrator agrees again.</p><p>That text can include names, addresses and amounts. The file itself is not sent.</p><p>Make sure your agreements with your own customers allow this. You can turn it off at any time.</p>{ai.error != null && <Failed error={ai.error} />}</div>
        <div className="mt-6 flex justify-end gap-3"><Button kind="secondary" onClick={() => setDialog(null)}>Keep it off</Button><Button busy={ai.busy} onClick={async () => { await ai.submit(true); setDialog(null); }}>Turn on and send documents</Button></div></Dialog>}
      {dialog === "new" && <NewOrganization onClose={() => setDialog(null)} />}
      {dialog === "delete" && <DeleteOrganization name={org.name} onClose={() => setDialog(null)} />}
    </>
  );
}

function NewOrganization({ onClose }: { onClose: () => void }) {
  const { me } = useSession();
  const { submit, busy, error, fields } = useAction(async (f: FormData) => {
    const next = await api<Me>("/organizations", { body: { name: f.get("name") } });
    const made = next.organizations.find((o) => !me.organizations.some((m) => m.id === o.id));
    if (made) setOrg(made.id);
    location.assign("/app");
  });
  return <Dialog title="Create another organization" onClose={onClose}><form className="space-y-5" onSubmit={(e) => { e.preventDefault(); submit(new FormData(e.currentTarget)); }}>
    <FormField label="Name" error={fields.name}>{(a) => <input {...a} name="name" required maxLength={120} className="input" />}</FormField>{error != null && !fields.name && <Failed error={error} />}
    <div className="flex justify-end gap-3"><Button kind="secondary" onClick={onClose}>Cancel</Button><Button type="submit" busy={busy}>Create organization</Button></div></form></Dialog>;
}

function DeleteOrganization({ name, onClose }: { name: string; onClose: () => void }) {
  const { me } = useSession();
  const { submit, busy, error, fields } = useAction(async (f: FormData) => {
    await api("/organization/delete", { body: { name: f.get("name"), password: f.get("password"), code: f.get("code") } });
    localStorage.removeItem("stratify.org");
    location.assign("/app");
  });
  return <Dialog title={`Delete ${name}?`} onClose={onClose}><form className="space-y-5" onSubmit={(e) => { e.preventDefault(); submit(new FormData(e.currentTarget)); }}>
    <p>Every document, value, comment and setting is removed for good, for everyone.</p>
    <FormField label={`Type "${name}" to confirm`} error={fields.name}>{(a) => <input {...a} name="name" required autoComplete="off" className="input" />}</FormField>
    <FormField label="Your password" error={fields.password}>{(a) => <input {...a} name="password" type="password" autoComplete="current-password" required className="input" />}</FormField>
    {me.two_factor && <FormField label="Code from your authenticator app" error={fields.code}>{(a) => <CodeInput {...a} />}</FormField>}
    {error != null && !Object.keys(fields).length && <Failed error={error} />}
    <div className="flex justify-end gap-3"><Button kind="secondary" onClick={onClose}>Cancel</Button><Button type="submit" kind="danger" busy={busy}>Delete permanently</Button></div></form></Dialog>;
}
