"use client";
import { useRef, useState } from "react";
import { useSession } from "@/components/session";
import { Heading } from "@/components/shell";
import { Button, Confirm, Failed, FormField, Loading, useAction, Scroll } from "@/components/ui";
import { api, useApi, type CustomField } from "@/lib/api";

const KINDS = { text: "Text", date: "Date", money: "Amount" };

export default function Fields() {
  const { allow } = useSession();
  const { data, error, mutate } = useApi<CustomField[]>("/custom-fields");
  const [removing, setRemoving] = useState<CustomField | null>(null);
  const form = useRef<HTMLFormElement>(null);
  const add = useAction(async (f: FormData) => {
    await api("/custom-fields", { body: { label: f.get("label"), type: f.get("type"), required: f.get("required") === "on", aliases: String(f.get("aliases")).split(",").map((s) => s.trim()).filter(Boolean) } });
    form.current?.reset(); await mutate();
  });
  return (
    <>
      <Heading title="Custom fields">Read extra values that matter to you, such as a job code or cost centre. They apply to documents uploaded or read again from now on.</Heading>
      {error && <Failed error={error} retry={() => mutate()} />}{!data && !error && <Loading what="fields" />}
      {data?.length === 0 && <p className="text-ink-soft">No custom fields yet.</p>}
      {!!data?.length && <Scroll label="Custom fields"><table className="data min-w-lg"><thead><tr><th scope="col">Field</th><th scope="col">Words to look for</th><th scope="col">Kind</th><th scope="col">Required</th><th><span className="sr-only">Actions</span></th></tr></thead><tbody>{data.map((f) => <tr key={f.id}><td className="font-semibold">{f.label}</td><td>{f.aliases.join(", ")}</td><td>{KINDS[f.type]}</td><td>{f.required ? "Yes" : "No"}</td><td className="text-right">{allow("admin") && <button type="button" className="link" onClick={() => setRemoving(f)}>Remove</button>}</td></tr>)}</tbody></table></Scroll>}
      {allow("admin") && <section className="mt-10"><h2 className="display text-xl">Add a field</h2><form ref={form} className="mt-3 max-w-xl space-y-4" onSubmit={(e) => { e.preventDefault(); add.submit(new FormData(e.currentTarget)); }}>
        <FormField label="Name" error={add.fields.label}>{(a) => <input {...a} name="label" required maxLength={60} className="input" placeholder="Job code" />}</FormField>
        <FormField label="Words printed before the value" hint="Separate several with commas." error={add.fields.aliases}>{(a) => <input {...a} name="aliases" required maxLength={300} className="input" placeholder="Job ref, Job no" />}</FormField>
        <FormField label="Kind of value">{(a) => <select {...a} name="type" className="input !w-auto">{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}</FormField>
        <label className="flex items-center gap-2"><input type="checkbox" name="required" className="size-4.5 accent-carbon" />Send documents without it to review</label>
        {add.error != null && !Object.keys(add.fields).length && <Failed error={add.error} />}<Button type="submit" busy={add.busy}>Add field</Button></form></section>}
      {removing && <Confirm title={`Remove ${removing.label}?`} action="Remove" onClose={() => setRemoving(null)} run={async () => { await api(`/custom-fields/${removing.id}`, { method: "DELETE" }); await mutate(); }}><p>It is no longer read from new documents, and its column leaves your exports.</p></Confirm>}
    </>
  );
}
