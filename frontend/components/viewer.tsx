"use client";
import { ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { apiUrl, useApi, type Doc, type Field } from "@/lib/api";
import { Button, cx, Failed, Loading } from "./ui";

/** Pages as pictures drawn by the server, with the place a value was read from marked on top. */
export function Viewer({ doc, field }: { doc: Doc; field: Field | null }) {
  if (doc.mime_type === "text/csv" || doc.mime_type.includes("spreadsheet")) return <Sheet id={doc.id} />;
  return <Pages doc={doc} field={field} />;
}

function Pages({ doc, field }: { doc: Doc; field: Field | null }) {
  const [zoom, setZoom] = useState(1);
  const [failed, setFailed] = useState<Record<number, boolean>>({});
  const mark = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    mark.current?.scrollIntoView({ block: "center", inline: "nearest", behavior: still ? "auto" : "smooth" });
  }, [field?.name, field?.page]);
  const pages = Math.max(1, doc.page_count ?? 1);
  return (
    <div>
      <div className="mb-2 flex items-center gap-2 text-sm">
        <Button small kind="secondary" aria-label="Zoom out" disabled={zoom <= 1} onClick={() => setZoom((z) => z - 0.5)}><ZoomOut size={17} aria-hidden /></Button>
        <Button small kind="secondary" aria-label="Zoom in" disabled={zoom >= 3} onClick={() => setZoom((z) => z + 0.5)}><ZoomIn size={17} aria-hidden /></Button>
        <span className="text-ink-soft">{pages > 1 ? `${pages} pages` : "1 page"}</span>
        <a className="link ml-auto" href={apiUrl(`/documents/${doc.id}/file`)}>Download original</a>
      </div>
      <div className="max-h-[70vh] overflow-auto bg-paper-deep p-3 lg:max-h-[calc(100dvh-12rem)]" tabIndex={0} role="region" aria-label="Original document">
        {Array.from({ length: pages }, (_, i) => i + 1).map((n) => (
          <div key={n} className="relative mb-3 bg-white last:mb-0" style={{ width: `${zoom * 100}%` }}>
            {failed[n] ? <p className="p-10 text-center">Page {n} could not be shown. Download the original to see it.</p>
              : <img src={apiUrl(`/documents/${doc.id}/pages/${n}`)} alt={`Page ${n} of ${doc.original_filename}`} loading={n > 1 ? "lazy" : undefined} className="block min-h-64 w-full" onError={() => setFailed((f) => ({ ...f, [n]: true }))} />}
            {field?.bbox && field.page === n && !failed[n] && (
              <div ref={mark} data-testid="evidence" className="absolute border-b-3 border-carbon bg-carbon/15" style={{
                left: `${field.bbox[0]! * 100 - 0.4}%`, top: `${field.bbox[1]! * 100 - 0.4}%`,
                width: `${(field.bbox[2]! - field.bbox[0]!) * 100 + 0.8}%`, height: `${(field.bbox[3]! - field.bbox[1]!) * 100 + 0.8}%` }} />)}
          </div>
        ))}
      </div>
    </div>
  );
}

function Sheet({ id }: { id: string }) {
  const { data, error } = useApi<string[][]>(`/documents/${id}/sheet`);
  if (error) return <Failed error={error} />;
  if (!data) return <Loading what="sheet" />;
  return (
    <div>
      <p className="mb-2 text-sm"><a className="link" href={apiUrl(`/documents/${id}/file`)}>Download original</a></p>
      <div className="max-h-[70vh] overflow-auto border border-rule" tabIndex={0} role="region" aria-label="Original spreadsheet">
        <table className="text-sm"><tbody>{data.map((r, i) => <tr key={i}><th scope="row" className="sticky left-0 bg-paper px-2 text-right font-normal text-ink-soft">{i + 1}</th>{r.map((c, j) => <td key={j} className={cx("max-w-72 truncate border border-paper-deep px-2 py-1")} title={c}>{c}</td>)}</tr>)}</tbody></table>
      </div>
    </div>
  );
}
