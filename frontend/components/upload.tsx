"use client";
import { Upload } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";
import { api, message, type UploadResult } from "@/lib/api";
import { count } from "@/lib/format";
import { useSession } from "./session";
import { Button, cx, Notice, Tick } from "./ui";

const ACCEPT = ".pdf,.jpg,.jpeg,.png,.csv,.xlsx";
const BATCH = 20;
const MAX = 20 * 1024 * 1024;

export function UploadBox({ onDone, sample }: { onDone: () => void; sample?: boolean }) {
  const { refresh } = useSession();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [progress, setProgress] = useState<{ sent: number; total: number } | null>(null);
  const [results, setResults] = useState<UploadResult[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function send(files: File[]) {
    if (!files.length || progress) return;
    setError(null);
    const tooBig = files.filter((f) => f.size > MAX);
    const good = files.filter((f) => f.size <= MAX);
    const all: UploadResult[] = tooBig.map((f) => ({ filename: f.name, outcome: "rejected", message: "This file is larger than 20 MB.", code: "file_too_large", document_id: null }));
    setResults(all);
    setProgress({ sent: 0, total: good.length });
    try {
      // Small groups keep each request short, so a dropped connection loses little and progress is real.
      for (let i = 0, size = 0; i < good.length; i += size) {
        let bytes = 0;
        for (size = 0; size < BATCH && i + size < good.length && (size === 0 || bytes + good[i + size]!.size <= MAX); size++) bytes += good[i + size]!.size;
        const form = new FormData();
        good.slice(i, i + size).forEach((f) => form.append("files", f));
        all.push(...(await api<UploadResult[]>("/documents", { form })));
        setResults([...all]);
        setProgress({ sent: i + size, total: good.length });
        onDone();
      }
    } catch (e) {
      setError(`${message(e)} ${count(good.length - (all.length - tooBig.length), "file was", "files were")} not uploaded.`);
    } finally {
      setProgress(null);
      refresh();
      onDone();
    }
  }

  const accepted = results.filter((r) => r.outcome === "accepted").length;
  return (
    <div>
      <div onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); send([...e.dataTransfer.files]); }}
        className={cx("flex flex-wrap items-center gap-x-5 gap-y-3 border-2 border-dashed px-5 py-6", over ? "border-carbon bg-carbon-wash" : "border-field bg-paper")}>
        <Upload aria-hidden className="text-carbon" />
        <div className="grow"><p className="font-semibold">Drop invoices, receipts or purchase orders here</p><p className="text-sm text-ink-soft">PDF, JPG, PNG, Excel or CSV, up to 20 MB each</p></div>
        <input ref={input} type="file" multiple accept={ACCEPT} className="sr-only" tabIndex={-1} aria-label="Files to upload" onChange={(e) => { send([...(e.target.files ?? [])]); e.target.value = ""; }} />
        {sample && <Button kind="secondary" busy={!!progress} onClick={async () => {
          const r = await fetch("/sample-invoice.pdf").catch(() => null);
          if (r?.ok) send([new File([await r.blob()], "sample-invoice.pdf", { type: "application/pdf" })]); else setError("The sample could not be loaded.");
        }}>Use a sample invoice</Button>}
        <Button busy={!!progress} onClick={() => input.current?.click()}>{progress ? `Uploading ${progress.sent} of ${progress.total}` : "Choose files"}</Button>
      </div>
      <div aria-live="polite" className="space-y-3 empty:hidden [&>*]:mt-3">
        {error && <Notice tone="error">{error}</Notice>}
        {accepted > 0 && !progress && <p className="flex items-center gap-2"><Tick draw />{count(accepted, "file")} uploaded. {accepted === 1 && <Link className="link" href={`/app/documents/${results.find((r) => r.outcome === "accepted")!.document_id}`}>Open it</Link>}</p>}
        {results.filter((r) => r.outcome !== "accepted").map((r, i) => (
          <Notice key={i} tone={r.outcome === "duplicate" ? "query" : "error"}><strong className="break-all">{r.filename}</strong>: {r.message} {r.document_id && <Link className="link" href={`/app/documents/${r.document_id}`}>Open the original</Link>}</Notice>
        ))}
      </div>
    </div>
  );
}
