"use client";
import { Download } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useSession } from "@/components/session";
import { Heading } from "@/components/shell";
import { Status } from "@/components/status";
import { Button, cx, Dialog, Empty, Failed, FormField, Loading } from "@/components/ui";
import { UploadBox } from "@/components/upload";
import { apiUrl, useApi, type DocRow, type Page } from "@/lib/api";
import { amount, count, day, issueName, STATUS, TYPES } from "@/lib/format";

const VIEWS: Record<string, [string, string[]]> = {
  all: ["All", []], review: ["To review", ["needs_review", "ready"]], approved: ["Approved", ["approved"]], rejected: ["Rejected", ["rejected"]], failed: ["Could not be read", ["failed"]],
};
const SIZE = 25;
const PASS = ["q", "doc_type", "currency", "vendor_id", "assigned_to", "date_from", "date_to", "min_total", "max_total", "issue", "sort", "order"];

export default function Page() { return <Suspense fallback={<Loading what="documents" />}><Library /></Suspense>; }

function Library() {
  const { allow, me } = useSession();
  const router = useRouter();
  const params = useSearchParams();
  const [exporting, setExporting] = useState(false);
  const linked = params.get("status")?.split(",").filter((s) => s in STATUS);
  const view = params.get("view") ?? "all";
  const page = Math.max(1, Number(params.get("page")) || 1);

  const query = new URLSearchParams();
  for (const k of PASS) { const v = params.get(k); if (v) query.set(k, v); }
  for (const s of linked ?? VIEWS[view]?.[1] ?? []) query.append("status", s);
  const list = new URLSearchParams(query);
  list.set("limit", String(SIZE)); list.set("offset", String((page - 1) * SIZE));

  const { data, error, mutate } = useApi<Page<DocRow>>(`/documents?${list}`, {
    keepPreviousData: true,
    refreshInterval: (d) => (d?.items.some((i) => i.status === "queued" || i.status === "processing") ? 1500 : 30000),
  });
  const set = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    if (!("page" in changes)) next.delete("page");
    for (const [k, v] of Object.entries(changes)) if (v) next.set(k, v); else next.delete(k);
    router.replace(`/app/documents?${next}`, { scroll: false });
  };
  const filtered = PASS.some((k) => !["sort", "order"].includes(k) && params.get(k));
  const pages = data ? Math.max(1, Math.ceil(data.total / SIZE)) : 1;

  return (
    <>
      <Heading title="Documents" actions={<Button kind="secondary" onClick={() => setExporting(true)}><Download size={18} aria-hidden />Export</Button>} />
      {allow("reviewer") && <UploadBox onDone={() => mutate()} />}
      <nav aria-label="Document status" className="mt-6 flex gap-1 overflow-x-auto border-b-2 border-ink">
        {Object.entries(VIEWS).map(([k, [label]]) => { const on = view === k && !linked; return (
          <button key={k} type="button" aria-current={on ? "true" : undefined} onClick={() => set({ view: k === "all" ? "" : k, status: "" })} className={cx("min-h-11 whitespace-nowrap rounded-t-sm px-4", on ? "bg-ink font-semibold text-white" : "hover:bg-paper")}>{label}</button>); })}
      </nav>
      <form key={params.get("q") ?? ""} className="flex flex-wrap items-end gap-3 py-4" role="search" onSubmit={(e) => { e.preventDefault(); set({ q: String(new FormData(e.currentTarget).get("q")).trim() }); }}>
        <label className="min-w-56 grow"><span className="mb-1 block text-sm font-semibold">Search</span><input name="q" type="search" maxLength={100} defaultValue={params.get("q") ?? ""} placeholder="Vendor, number, PO or file name" className="input" /></label>
        <Button type="submit" kind="secondary">Search</Button>
        <label><span className="mb-1 block text-sm font-semibold">Type</span><select className="input" value={params.get("doc_type") ?? ""} onChange={(e) => set({ doc_type: e.target.value })}><option value="">Any type</option>{Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label><span className="mb-1 block text-sm font-semibold">Dated from</span><input type="date" className="input" value={params.get("date_from") ?? ""} onChange={(e) => set({ date_from: e.target.value })} /></label>
        <label><span className="mb-1 block text-sm font-semibold">Dated to</span><input type="date" className="input" value={params.get("date_to") ?? ""} onChange={(e) => set({ date_to: e.target.value })} /></label>
        <label><span className="mb-1 block text-sm font-semibold">Currency</span><input key={params.get("currency")} className="input !w-24 uppercase" maxLength={3} pattern="[A-Za-z]{3}" title="Three letters, such as EUR" defaultValue={params.get("currency") ?? ""} onBlur={(e) => { const v = e.target.value.toUpperCase(); if ((!v || /^[A-Z]{3}$/.test(v)) && v !== (params.get("currency") ?? "")) set({ currency: v }); }} /></label>
        <label><span className="mb-1 block text-sm font-semibold">Sort by</span><select className="input" value={`${params.get("sort") ?? "created_at"}:${params.get("order") ?? "desc"}`} onChange={(e) => { const [sort, order] = e.target.value.split(":"); set({ sort: sort!, order: order! }); }}>
          <option value="created_at:desc">Newest upload</option><option value="created_at:asc">Oldest upload</option><option value="issue_date:desc">Newest date</option><option value="due_date:asc">Due soonest</option><option value="total:desc">Largest total</option><option value="total:asc">Smallest total</option><option value="vendor:asc">Vendor A to Z</option></select></label>
        <label className="flex min-h-11 items-center gap-2"><input type="checkbox" className="size-4.5 accent-carbon" checked={params.get("assigned_to") === me.id} onChange={(e) => set({ assigned_to: e.target.checked ? me.id : "" })} />Assigned to me</label>
      </form>
      {(filtered || linked) && <p className="pb-3 text-sm">{params.get("issue") && <>Showing: <strong>{issueName(params.get("issue")!)}</strong>. </>}{linked && <>Showing: <strong>{linked.map((s) => STATUS[s as DocRow["status"]]).join(", ")}</strong>. </>}<button type="button" className="link" onClick={() => router.replace("/app/documents")}>Clear filters</button></p>}
      {error && <Failed error={error} retry={() => mutate()} />}
      {!data && !error && <Loading what="documents" />}
      {data && !data.items.length && (filtered || view !== "all" || linked ? <Empty title="No documents match">Try fewer filters or a different spelling.</Empty> : <Empty title="No documents yet">{allow("reviewer") ? "Upload one above. It is usually read within a few seconds." : "Documents your team uploads will appear here."}</Empty>)}
      {data && data.items.length > 0 && (<>
        <div className="relative overflow-x-auto" role="region" aria-label="Documents" tabIndex={0}>
          <table className="data min-w-3xl">
            <thead><tr><th scope="col">Document</th><th scope="col">Type</th><th scope="col">Date</th><th scope="col">Due</th><th scope="col" className="num">Total</th><th scope="col">Status</th></tr></thead>
            <tbody>{data.items.map((d) => (
              <tr key={d.id} className="hover:bg-paper">
                <td><Link href={`/app/documents/${d.id}`} className="link break-words font-semibold">{d.vendor_name ?? d.original_filename}</Link><div className="text-sm text-ink-soft">{d.invoice_number ?? (d.vendor_name ? "No number" : `Uploaded ${day(d.created_at)}`)}</div></td>
                <td>{d.doc_type ? TYPES[d.doc_type] : ""}</td><td className="whitespace-nowrap">{day(d.issue_date)}</td><td className="whitespace-nowrap">{day(d.due_date)}</td>
                <td className="num font-semibold">{amount(d.total, d.currency)}</td>
                <td><Status status={d.status} />{d.issue_count > 0 && ["needs_review", "ready"].includes(d.status) && <div className="pl-5.5 text-sm text-ink-soft">{count(d.issue_count, "question")}</div>}</td>
              </tr>))}</tbody>
          </table>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 py-4 text-sm"><p>{count(data.total, "document")}</p>
          {pages > 1 && <div className="flex items-center gap-3"><Button small kind="secondary" disabled={page <= 1} onClick={() => set({ page: String(page - 1) })}>Previous</Button><span>Page {page} of {pages}</span><Button small kind="secondary" disabled={page >= pages} onClick={() => set({ page: String(page + 1) })}>Next</Button></div>}</div>
      </>)}
      {exporting && <ExportDialog query={query} onClose={() => setExporting(false)} />}
    </>
  );
}

function ExportDialog({ query, onClose }: { query: URLSearchParams; onClose: () => void }) {
  const [format, setFormat] = useState("xlsx");
  const statuses = query.getAll("status");
  const href = () => { const q = new URLSearchParams(query); q.set("format", format === "lines" ? "csv" : format); if (format === "lines") q.set("rows", "line_items"); return `${apiUrl("/documents/export")}&${q}`; };
  return (
    <Dialog title="Export documents" onClose={onClose}>
      <p className="mb-4">{statuses.length ? "Exports every document in the current view, including any that are not approved." : "Exports approved documents that match the current filters."}</p>
      <FormField label="Format">{(a) => <select {...a} className="input" value={format} onChange={(e) => setFormat(e.target.value)}><option value="xlsx">Excel, with a sheet for line items</option><option value="csv">CSV, one row per document</option><option value="lines">CSV, one row per line item</option><option value="json">JSON</option></select>}</FormField>
      <div className="mt-6 flex justify-end gap-3"><Button kind="secondary" onClick={onClose}>Cancel</Button><a href={href()} download onClick={onClose} className="inline-flex min-h-11 items-center gap-2 rounded-sm bg-carbon px-4.5 font-semibold text-white hover:bg-carbon-deep"><Download size={18} aria-hidden />Download</a></div>
    </Dialog>
  );
}
