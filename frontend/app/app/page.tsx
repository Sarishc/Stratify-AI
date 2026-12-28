"use client";
import Link from "next/link";
import { useState } from "react";
import { DailyChart } from "@/components/chart";
import { useSession } from "@/components/session";
import { Heading } from "@/components/shell";
import { ButtonLink, Empty, Failed, Loading, Tick } from "@/components/ui";
import { UploadBox } from "@/components/upload";
import { useApi, type Metrics } from "@/lib/api";
import { amount, count, issueName, percent, seconds } from "@/lib/format";

export default function Overview() {
  const { org, allow } = useSession();
  const [days, setDays] = useState(30);
  const { data: m, error, mutate } = useApi<Metrics>(`/metrics?days=${days}`, { refreshInterval: 15000 });
  const fresh = org.plan.documents_used === 0 && m?.received === 0;
  return (
    <>
      <Heading title="Overview" actions={<label className="flex items-center gap-2 text-sm">Period
        <select className="input !min-h-9 !w-auto !py-1" value={days} onChange={(e) => setDays(Number(e.target.value))}><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option><option value={365}>Last year</option></select></label>} />
      {allow("reviewer") && <UploadBox onDone={() => mutate()} sample={fresh} />}
      {error && <div className="mt-6"><Failed error={error} retry={() => mutate()} /></div>}
      {!m && !error && <Loading what="figures" />}
      {m && fresh && <div className="mt-8 max-w-2xl"><h2 className="display text-xl">Start with one document</h2><p className="mt-2 text-ink-soft">Upload an invoice, or use the sample: its total has two digits swapped, so you can see what Stratify does when something is wrong. {allow("admin") && <Link className="link" href="/app/settings/members">Invite a colleague</Link>}</p></div>}
      {m && !fresh && (<>
        <section aria-labelledby="queue" className="mt-8 flex flex-wrap items-center justify-between gap-4 border-y-2 border-ink py-5">
          <h2 id="queue" className="display text-2xl">{m.awaiting_review ? `${count(m.awaiting_review, "document")} waiting for you` : <span className="inline-flex items-center gap-2"><Tick draw className="size-7" />Nothing is waiting for review</span>}</h2>
          {m.awaiting_review > 0 && <ButtonLink href="/app/documents?view=review">Review documents</ButtonLink>}
        </section>

        <div className="mt-10 grid gap-x-12 gap-y-10 xl:grid-cols-2">
          <section aria-labelledby="work"><h2 id="work" className="mb-2 text-lg font-bold">Processing</h2>
            <DailyChart days={m.daily} />
            <Figures rows={[
              ["Documents received", m.received.toLocaleString("en-US")],
              ["Read successfully", percent(m.success_rate), `${m.processed} read, ${m.failed} could not be read`],
              ["Typical reading time", m.median_seconds === null ? "Not enough data" : seconds(m.median_seconds), "Median"],
              ["AI cost", `$${amount(m.ai_cost_usd)}`, m.ai_cost_per_document_usd !== null ? `$${amount(m.ai_cost_per_document_usd)} a document` : undefined],
            ]} />
          </section>
          <section aria-labelledby="quality"><h2 id="quality" className="mb-2 text-lg font-bold">Quality, measured on what you approved</h2>
            <Figures rows={[
              ["Values read correctly", percent(m.accuracy.rate, 1), m.accuracy.fields_checked ? `${m.accuracy.fields_correct} of ${m.accuracy.fields_checked} values were approved unchanged` : "Approve a document to start measuring"],
              ["Approved without a change", percent(m.untouched_rate), `${count(m.approved, "document")} approved`],
            ]} />
            {m.estimated_minutes_saved !== 0 && <><h3 className="mb-1 mt-8 font-bold">Estimated time {m.estimated_minutes_saved < 0 ? "lost" : "saved"}</h3>
            <p><span className="display text-2xl">{Math.abs(m.estimated_minutes_saved) >= 90 ? `${(Math.abs(m.estimated_minutes_saved) / 60).toFixed(1)} hours` : count(Math.round(Math.abs(m.estimated_minutes_saved)), "minute")}</span></p>
            <p className="mt-1 text-sm text-ink-soft">Typing at {Number(m.minutes_saved_per_doc)} minutes a document, less the time you really spent checking. <Link className="link" href="/app/value">See the value report</Link></p></>}
          </section>
          <section aria-labelledby="spend"><h2 id="spend" className="mb-2 text-lg font-bold">Approved invoices and receipts</h2>
            {m.spend.length ? <table className="data"><thead><tr><th scope="col">Currency</th><th scope="col" className="num">Documents</th><th scope="col" className="num">Total</th></tr></thead>
              <tbody>{m.spend.map((s) => <tr key={s.currency}><td>{s.currency ?? "Not stated"}</td><td className="num">{s.documents}</td><td className="num font-semibold">{amount(s.total)}</td></tr>)}</tbody></table>
              : <p className="text-ink-soft">Totals appear when documents are approved. Currencies are never mixed or converted.</p>}
          </section>
          <section aria-labelledby="issues"><h2 id="issues" className="mb-2 text-lg font-bold">What needs attention</h2>
            {m.issues.length ? <ul className="border-t border-rule">{(m.issues as { code: string; documents: number }[]).map((i) => <li key={i.code} className="border-b border-rule"><Link href={`/app/documents?issue=${i.code}`} className="flex min-h-11 items-center justify-between gap-4 hover:bg-paper"><span className="link">{issueName(i.code)}</span><span className="pr-2 tabular-nums">{count(i.documents, "document")}</span></Link></li>)}</ul>
              : <p className="text-ink-soft">No open questions on documents in this period.</p>}
          </section>
        </div></>)}
      {m && !m.received && !fresh && <div className="mt-6"><Empty title="No documents in this period">Choose a longer period to see earlier work.</Empty></div>}
    </>
  );
}

function Figures({ rows }: { rows: [string, string, string?][] }) {
  return <dl>{rows.map(([k, v, note]) => <div key={k} className="grid grid-cols-[1fr_auto] items-baseline gap-x-4 border-b border-rule py-2.5"><dt>{k}</dt><dd className="text-right font-semibold tabular-nums">{v}</dd>{note && <dd className="text-sm text-ink-soft">{note}</dd>}</div>)}</dl>;
}
