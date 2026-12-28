"use client";
import { Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, useApi, type Doc, type DocRow, type Field, type HistoryItem, type Member, type Page } from "@/lib/api";
import { amount, count, editable as cents, issueName, moment, plain, seconds, TYPES } from "@/lib/format";
import { describe } from "@/lib/activity";
import { useReviewTimer } from "@/lib/review-timer";
import { DocumentAccounting } from "./accounting";
import { useSession } from "./session";
import { Status } from "./status";
import { Button, Confirm, cx, Dialog, Failed, FormField, Loading, Notice, Tick, useAction, Scroll } from "./ui";
import { Viewer } from "./viewer";

type Draft = Record<string, string>;
type Row = { description: string; quantity: string; unit_price: string; amount: string };
const COLS = [["description", "Description"], ["quantity", "Quantity"], ["unit_price", "Unit price"], ["amount", "Amount"]] as const;
const toRows = (d: Doc): Row[] => d.line_items.map((l) => ({ description: l.description ?? "", quantity: plain(l.quantity), unit_price: cents(l.unit_price), amount: cents(l.amount) }));

export function Review({ id }: { id: string }) {
  const { data: doc, error, mutate } = useApi<Doc>(`/documents/${id}`, {
    revalidateOnFocus: false, refreshInterval: (d) => (d && ["queued", "processing"].includes(d.status) ? 1000 : 0),
  });
  const { allow } = useSession();
  const flush = useReviewTimer(id, !!doc && ["needs_review", "ready"].includes(doc.status) && allow("reviewer"));
  if (error) return error.status === 404 ? <Notice tone="error">This document does not exist or was deleted. <Link className="link" href="/app/documents">Back to documents</Link></Notice> : <Failed error={error} retry={() => mutate()} />;
  if (!doc) return <Loading what="document" />;
  // A new version of the document starts a fresh form, so nothing typed against an old version is kept by accident.
  return <Workspace key={doc.version} doc={doc} flush={flush} update={(d) => mutate(d, { revalidate: !d })} />;
}

function Workspace({ doc, flush, update }: { doc: Doc; flush: () => Promise<void>; update: (d?: Doc) => Promise<unknown> }) {
  const { allow } = useSession();
  const router = useRouter();
  const [focus, setFocus] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft>({});
  const [rows, setRows] = useState<Row[] | null>(null);
  const [type, setType] = useState<string | null>(null);
  const [ask, setAsk] = useState<"approve" | "reject" | "delete" | "retry" | null>(null);
  const open = doc.status === "needs_review" || doc.status === "ready";
  const editable = open && allow("reviewer");
  const dirty = Object.keys(draft).length > 0 || rows !== null || type !== null;
  const field = doc.fields.find((f) => f.name === focus) ?? null;

  const save = useAction(async () => {
    await update(await api<Doc>(`/documents/${doc.id}`, { method: "PATCH", body: {
      version: doc.version, fields: Object.fromEntries(Object.entries(draft).map(([k, v]) => [k, v.trim() || null])),
      line_items: rows?.filter((r) => Object.values(r).some((v) => v.trim())).map((r) => ({ description: r.description.trim() || null, quantity: r.quantity.trim() || null, unit_price: r.unit_price.trim() || null, amount: r.amount.trim() || null })) ?? null,
      ...(type ? { doc_type: type } : {}) } }));
  });
  const act = async (path: string, body: object) => { await flush(); await update(await api<Doc>(`/documents/${doc.id}/${path}`, { body: { version: doc.version, ...body } })); };
  const approve = useAction(() => act("approve", {}));
  const reopen = useAction(() => act("reopen", {}));
  const next = useApi<Page<DocRow>>(["approved", "rejected"].includes(doc.status) ? "/documents?status=needs_review&status=ready&sort=created_at&order=asc&limit=2" : null);
  const following = next.data?.items.find((d) => d.id !== doc.id);

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    addEventListener("beforeunload", warn);
    return () => removeEventListener("beforeunload", warn);
  }, [dirty]);

  const failure = save.error ?? approve.error ?? reopen.error;
  const stale = failure instanceof ApiError && failure.code === "stale";
  return (
    <>
      <div className="mb-5">
        <Link href="/app/documents?view=review" className="link text-sm">Documents</Link>
        <div className="mt-1 flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <div className="min-w-0"><h1 className="display break-words text-2xl sm:text-3xl">{doc.vendor_name ?? doc.original_filename}</h1>
            <p className="mt-1 flex flex-wrap items-center gap-x-4 text-ink-soft"><Status status={doc.status} />{doc.reviewed_by && <span>by {doc.reviewed_by}, {moment(doc.reviewed_at!)}</span>}{doc.invoice_number && <span>{doc.invoice_number}</span>}</p></div>
          <div className="flex flex-wrap gap-2">
            {editable && (<>
              <Button kind="secondary" onClick={() => setAsk("reject")}>Reject</Button>
              <Button busy={approve.busy} disabled={dirty} title={dirty ? "Save your changes first" : undefined} onClick={() => (doc.issues.length ? setAsk("approve") : approve.submit())}>Approve</Button>
            </>)}
            {["approved", "rejected"].includes(doc.status) && allow("reviewer") && <Button kind="secondary" busy={reopen.busy} onClick={() => reopen.submit()}>Reopen</Button>}
            {following && <Button onClick={() => router.push(`/app/documents/${following.id}`)}>Review next document</Button>}
          </div>
        </div>
      </div>
      {failure != null && <div className="mb-4">{stale ? <Notice tone="error">Someone else changed this document while you had it open. <button type="button" className="link font-semibold" onClick={() => update()}>Load the latest version</button>. Your unsaved changes will be lost.</Notice> : <Failed error={failure} />}</div>}
      {doc.rejection_reason && <Notice tone="query" className="mb-4">Rejected: {doc.rejection_reason}</Notice>}
      {doc.status === "failed" && <Notice tone="error" className="mb-4">{doc.error_message}</Notice>}
      {["queued", "processing"].includes(doc.status) && <Notice className="mb-4">Reading the document. The values appear here when it is done.</Notice>}

      <div className="grid gap-8 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
        <div className="lg:sticky lg:top-6 lg:self-start"><Viewer doc={doc} field={field} /></div>
        <div className="min-w-0 space-y-8">
          {doc.issues.length > 0 && (
            <section aria-label="Questions" className="border-l-4 border-pencil bg-pencil-wash px-4 py-3">
              <h2 className="font-bold">{count(doc.issues.length, "question")} to settle</h2>
              <ul className="mt-1 space-y-1.5">{doc.issues.map((i, n) => (
                <li key={n}><span className="font-semibold text-pencil">{issueName(i.code)}.</span> {i.message} {i.field && doc.fields.some((f) => f.name === i.field) && editable && <button type="button" className="link" onClick={() => { setFocus(i.field); document.getElementById(`f-${i.field}`)?.focus(); }}>Go to field</button>}{i.code === "duplicate" && doc.duplicate_of && <Link className="link" href={`/app/documents/${doc.duplicate_of}`}>Open the other document</Link>}</li>))}</ul>
            </section>)}
          {doc.fields.length > 0 && (
            <form onSubmit={(e) => { e.preventDefault(); if (dirty) save.submit(); }} onKeyDown={(e) => { if ((e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); if (dirty) save.submit(); } }}>
              <section aria-labelledby="values">
                <h2 id="values" className="mb-2 text-lg font-bold">Values</h2>
                <div className="border-t-2 border-ink">
                  <div className="grid items-center gap-x-3 border-b border-rule py-1.5 sm:grid-cols-[9rem_1fr_7rem]"><label htmlFor="doc-type">Type</label>
                    <select id="doc-type" className="input !min-h-10" disabled={!editable} value={type ?? doc.doc_type ?? "other"} onChange={(e) => setType(e.target.value === doc.doc_type ? null : e.target.value)}>{Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></div>
                  {doc.fields.map((f) => <Value key={f.name} f={f} editable={editable} active={focus === f.name} flagged={doc.issues.some((i) => i.field === f.name)}
                    draft={draft[f.name]} error={save.fields[f.name] ?? save.fields[`fields.${f.name}`]} onFocus={() => setFocus(f.name)}
                    onChange={(v) => setDraft((d) => { const n = { ...d, [f.name]: v }; if (v === shown(f)) delete n[f.name]; return n; })} />)}
                </div>
              </section>
              <Lines doc={doc} editable={editable} rows={rows} setRows={setRows} />
              {editable && (dirty || save.busy) && (
                <div className="sticky bottom-0 z-10 -mx-2 mt-4 flex flex-wrap items-center gap-3 border-t-2 border-ink bg-white px-2 py-3">
                  <Button type="submit" busy={save.busy}>Save changes</Button><Button kind="secondary" onClick={() => { setDraft({}); setRows(null); setType(null); }}>Discard</Button>
                  <span className="text-sm text-ink-soft">The checks run again when you save.</span></div>)}
            </form>)}
          {["approved", "needs_review", "ready"].includes(doc.status) && <DocumentAccounting doc={doc} />}
          <Assign doc={doc} update={update} />
          <History doc={doc} />
          <section aria-labelledby="about" className="border-t border-rule pt-4 text-sm text-ink-soft"><h2 id="about" className="sr-only">About this document</h2>
            <p className="break-words">{doc.original_filename}. Uploaded {moment(doc.created_at)}{doc.uploaded_by ? ` by ${doc.uploaded_by}` : " through the API"}.{doc.processing_ms !== null && ` Reading took ${seconds(doc.processing_ms / 1000).toLowerCase()}.`}{doc.extractor?.includes("+") && " Checked by an outside AI provider."}</p>
            <div className="mt-2 flex gap-4">
              {(open || doc.status === "failed") && allow("reviewer") && <button type="button" className="link" onClick={() => setAsk("retry")}>Read again</button>}
              {allow("admin") && <button type="button" className="font-semibold text-pencil underline underline-offset-3" onClick={() => setAsk("delete")}>Delete document</button>}</div>
          </section>
        </div>
      </div>
      {ask === "approve" && <Confirm title="Approve with open questions?" action="Approve anyway" danger={false} onClose={() => setAsk(null)} run={() => act("approve", { acknowledge_issues: true })}>
        <p>These questions are still open. Your name is recorded with the approval.</p><ul className="list-disc space-y-1 pl-5">{doc.issues.map((i, n) => <li key={n}>{i.message}</li>)}</ul></Confirm>}
      {ask === "reject" && <Reject onClose={() => setAsk(null)} run={(reason) => act("reject", { reason })} />}
      {ask === "retry" && <Confirm title="Read this document again?" action="Read again" danger={false} onClose={() => setAsk(null)} run={async () => { await api(`/documents/${doc.id}/retry`, { method: "POST" }); await update(); }}><p>The values are replaced by a new reading, including any corrections you made.</p></Confirm>}
      {ask === "delete" && <Confirm title="Delete this document?" action="Delete permanently" onClose={() => setAsk(null)} run={async () => { await api(`/documents/${doc.id}`, { method: "DELETE" }); router.push("/app/documents"); }}><p>The file, its values, comments and history are removed for good. The activity log keeps a record that it was deleted, without its contents.</p></Confirm>}
    </>
  );
}

const shown = (f: Field) => (f.type === "money" ? cents(f.value) : f.value ?? "");

function Value({ f, editable, active, flagged, draft, error, onFocus, onChange }: { f: Field; editable: boolean; active: boolean; flagged: boolean; draft?: string; error?: string; onFocus: () => void; onChange: (v: string) => void }) {
  const id = `f-${f.name}`;
  const confidence = f.confidence === null ? null : Math.round(Number(f.confidence) * 100);
  const note = draft !== undefined ? "Not saved" : f.corrected ? "Corrected" : f.value === null ? (f.required ? "Missing" : "Not found") : `${confidence}% sure`;
  const sure = f.value !== null && !flagged && (f.corrected || (confidence ?? 0) >= 85);
  return (
    <div className={cx("grid items-center gap-x-3 border-b border-rule py-1.5 sm:grid-cols-[9rem_1fr_7rem]", active && "bg-paper")}>
      <label htmlFor={id}>{f.label}{f.required && <span className="text-ink-soft"> (required)</span>}</label>
      <div>
        <input id={id} className={cx("input !min-h-10", f.type === "money" && "tabular-nums")} type={f.type === "date" ? "date" : "text"} inputMode={f.type === "money" ? "decimal" : undefined} maxLength={300}
          readOnly={!editable} value={draft ?? shown(f)} onFocus={onFocus} onChange={(e) => onChange(e.target.value)} aria-describedby={`${id}-n`} aria-invalid={!!error || undefined} />
        {error && <p className="text-sm font-semibold text-pencil">{error}</p>}
        {f.corrected && f.extracted_value !== f.value && <p className="text-sm text-ink-soft">Read as: {(f.type === "money" ? cents(f.extracted_value) : f.extracted_value) || "nothing"}</p>}
        {f.basis && draft === undefined && <p className="text-sm text-ink-soft">{f.basis}</p>}
      </div>
      <span id={`${id}-n`} className={cx("flex items-center gap-1 text-sm", sure ? "text-tick" : f.value === null && !f.required ? "text-ink-soft" : "font-semibold text-query")}>{sure && draft === undefined && <Tick className="size-4" />}{note}</span>
    </div>
  );
}

function Lines({ doc, editable, rows, setRows }: { doc: Doc; editable: boolean; rows: Row[] | null; setRows: (r: Row[] | null) => void }) {
  const list = rows ?? toRows(doc);
  if (!list.length && !editable) return null;
  const change = (i: number, k: keyof Row, v: string) => setRows(list.map((r, n) => (n === i ? { ...r, [k]: v } : r)));
  return (
    <section aria-labelledby="lines" className="mt-8">
      <h2 id="lines" className="mb-2 text-lg font-bold">Line items</h2>
      <Scroll label="Line items">
        <table className="data min-w-lg"><thead><tr>{COLS.map(([k, label]) => <th key={k} scope="col" className={cx("!px-1.5", k !== "description" && "num")}>{label}</th>)}{editable && <th><span className="sr-only">Remove</span></th>}</tr></thead>
          <tbody>{list.map((r, i) => (
            <tr key={i}>{COLS.map(([k, label]) => <td key={k} className={cx("!px-1 !py-1", k !== "description" && "num !w-24")}>{editable
              ? <input aria-label={`${label}, line ${i + 1}`} className={cx("input !min-h-9 !px-2 !py-1 text-[0.95rem]", k !== "description" && "text-right tabular-nums")} inputMode={k === "description" ? undefined : "decimal"} maxLength={k === "description" ? 1000 : 24} value={r[k]} onChange={(e) => change(i, k, e.target.value)} />
              : k === "description" ? r[k] : k === "quantity" ? r[k] : amount(r[k])}</td>)}
              {editable && <td className="!px-0 !py-1"><button type="button" aria-label={`Remove line ${i + 1}`} className="grid size-9 place-items-center rounded-sm hover:bg-pencil-wash" onClick={() => setRows(list.filter((_, n) => n !== i))}><Trash2 size={16} aria-hidden /></button></td>}</tr>))}</tbody></table>
      </Scroll>
      {editable && <Button small kind="quiet" className="mt-2" onClick={() => setRows([...list, { description: "", quantity: "", unit_price: "", amount: "" }])}><Plus size={16} aria-hidden />Add line</Button>}
    </section>
  );
}

function Assign({ doc, update }: { doc: Doc; update: (d?: Doc) => Promise<unknown> }) {
  const { allow } = useSession();
  const { data } = useApi<Member[]>("/members");
  const { submit, busy, error } = useAction(async (user_id: string | null) => { await api(`/documents/${doc.id}/assignee`, { method: "PUT", body: { user_id } }); await update(); });
  if (!data) return null;
  return (
    <div><FormField label="Assigned to">{(a) => <select {...a} className="input max-w-sm" disabled={busy || !allow("reviewer")} value={doc.assigned_to ?? ""} onChange={(e) => submit(e.target.value || null)}><option value="">Nobody</option>{data.filter((m) => m.role !== "viewer").map((m) => <option key={m.user_id} value={m.user_id}>{m.full_name}</option>)}</select>}</FormField>
      {error != null && <Failed error={error} />}</div>
  );
}

function History({ doc }: { doc: Doc }) {
  const { allow } = useSession();
  const { data, error, mutate } = useApi<HistoryItem[]>(`/documents/${doc.id}/history`);
  const [text, setText] = useState("");
  const add = useAction(async () => { await api(`/documents/${doc.id}/comments`, { body: { body: text } }); setText(""); await mutate(); });
  const value = (v: string | null | undefined) => v ?? "nothing";
  return (
    <section aria-labelledby="history"><h2 id="history" className="mb-2 text-lg font-bold">Comments and history</h2>
      {allow("reviewer") && (
        <form className="mb-4 flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim()) add.submit(); }}>
          <label className="grow"><span className="sr-only">Comment</span><textarea className="input !min-h-11" rows={1} maxLength={2000} placeholder="Leave a comment for your team" value={text} onChange={(e) => setText(e.target.value)} /></label>
          <Button type="submit" kind="secondary" busy={add.busy} disabled={!text.trim()}>Comment</Button></form>)}
      {(error ?? add.error) != null && <Failed error={error ?? add.error} />}
      <ol>{data?.map((h, i) => (
        <li key={i} className="border-b border-rule py-2.5"><p className="text-sm text-ink-soft"><strong className="text-ink">{h.actor}</strong>, {moment(h.at)}</p>
          {h.kind === "comment" ? <p className="whitespace-pre-wrap break-words">{h.text}</p> : h.kind === "correction" ? <p className="break-words">Changed {h.field}: <del className="text-ink-soft">{value(h.old_value)}</del> to <strong>{value(h.new_value)}</strong></p> : <p>{describe(h.text ?? "")}</p>}</li>))}</ol>
    </section>
  );
}

function Reject({ onClose, run }: { onClose: () => void; run: (reason: string) => Promise<unknown> }) {
  const { submit, busy, error } = useAction(async (reason: string) => { await run(reason); onClose(); });
  return (
    <Dialog title="Reject this document" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); submit(String(new FormData(e.currentTarget).get("reason"))); }}>
        <FormField label="Reason" hint="Kept with the document so others know why.">{(a) => <textarea {...a} name="reason" required maxLength={500} className="input min-h-24" />}</FormField>
        {error != null && <div className="mt-3"><Failed error={error} /></div>}
        <div className="mt-6 flex justify-end gap-3"><Button kind="secondary" onClick={onClose}>Cancel</Button><Button type="submit" kind="danger" busy={busy}>Reject</Button></div>
      </form>
    </Dialog>
  );
}
