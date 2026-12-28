"use client";
import Link from "next/link";
import { useState } from "react";
import { useSession } from "@/components/session";
import { Heading } from "@/components/shell";
import { Button, Failed, FormField, Loading, Notice, useAction } from "@/components/ui";
import { api, useApi, type Org, type ValueReport } from "@/lib/api";
import { amount, count, day, percent, plain, seconds } from "@/lib/format";

const PLANS = [["", "Your plan"], ["starter", "Starter"], ["growth", "Growth"], ["business", "Business"]] as const;
const share = (a: number, b: number) => (b ? percent(a / b, 1) : "Not measured yet");
const hours = (minutes: number) => { const m = Math.abs(minutes); return m >= 90 ? `${(m / 60).toFixed(1)} hours` : count(Math.round(m), "minute"); };
const money = (v: string) => `${Number(v) < 0 ? "−" : ""}$${amount(String(Math.abs(Number(v))))}`;

export default function Value() {
  const { org, allow, refresh } = useSession();
  const [days, setDays] = useState(30);
  const [plan, setPlan] = useState("");
  const { data: r, error, mutate } = useApi<ValueReport>(`/value-report?days=${days}${plan ? `&plan=${plan}` : ""}`);
  const save = useAction(async (f: FormData) => {
    const rate = String(f.get("rate")).trim();
    await api<Org>("/organization", { method: "PATCH", body: { minutes_saved_per_doc: String(f.get("minutes")), labour_usd_per_hour: rate || null } });
    await Promise.all([mutate(), refresh()]);
  });
  const saved = r?.estimate_minutes_saved ?? null;
  return (
    <>
      <Heading title="Value report" actions={<div className="flex flex-wrap items-center gap-2 text-sm print:hidden">
        <label className="flex items-center gap-2">Period<select className="input !min-h-9 !w-auto !py-1" value={days} onChange={(e) => setDays(Number(e.target.value))}><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option><option value={365}>Last year</option></select></label>
        <label className="flex items-center gap-2">Price of<select className="input !min-h-9 !w-auto !py-1" value={plan} onChange={(e) => setPlan(e.target.value)}>{PLANS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        <Button kind="secondary" onClick={() => print()}>Print</Button></div>}>
        Does Stratify save {org.name} time and money? Measured figures and estimates are kept apart.</Heading>
      {error && <Failed error={error} retry={() => mutate()} />}
      {!r && !error && <Loading what="report" />}
      {r && (<>
        <section aria-labelledby="answer" className="border-y-2 border-ink py-5">
          <h2 id="answer" className="display text-2xl">{saved === null ? "Approve a few documents to see an answer" : saved >= 0 ? `About ${hours(saved)} saved` : `About ${hours(saved)} lost`}</h2>
          <p className="mt-2 max-w-3xl">{saved === null ? "The time you spend on each document is measured while you check it. The report needs at least one approved document."
            : <>An estimate for {count(r.timed_documents, "approved document")}, {day(r.first_day)} to {day(r.last_day)}: typing each by hand at {Number(r.manual_minutes)} minutes, less the {hours(r.review_seconds_total / 60)} your team really spent checking.
              {r.estimate_net_usd !== null && <> At ${amount(r.labour_usd_per_hour!)} an hour that is worth {money(r.estimate_labour_usd!)}. After {money(r.plan_usd)} for {r.plan}, {Number(r.estimate_net_usd) >= 0 ? "you are ahead by" : "you are behind by"} {money(String(Math.abs(Number(r.estimate_net_usd))))}.</>}</>}</p>
          {r.timed_documents > 0 && r.timed_documents < 30 && <p className="mt-2 max-w-3xl text-sm text-ink-soft">Based on few documents. Thirty or more of your own give a fairer picture.</p>}
        </section>

        <div className="mt-10 grid gap-x-12 gap-y-10 xl:grid-cols-2">
          <section aria-labelledby="measured"><h2 id="measured" className="mb-2 text-lg font-bold">Measured</h2>
            <Rows rows={[
              ["Documents read", r.read.toLocaleString("en-US"), `${r.received} received, ${r.failed} could not be read`],
              ["Approved", r.approved.toLocaleString("en-US"), `${r.rejected} rejected`],
              ["Key values right", share(r.key_values_correct, r.key_values_checked), `${r.key_values_correct} of ${r.key_values_checked}: supplier, number, date, currency and total, against what you approved`],
              ["All values right", share(r.all_values_correct, r.all_values_checked), `${r.all_values_correct} of ${r.all_values_checked}`],
              ["Approved without a change", share(r.approved_unchanged, r.approved), `${r.approved_unchanged} of ${r.approved} documents`],
              ["Marked ready, but a key value was wrong", String(r.passed_but_corrected), `Of ${r.passed_as_ready} marked ready and then approved. This should be 0`],
              ["Time to check a document", r.review_seconds_median === null ? "Not measured yet" : seconds(r.review_seconds_median), "Median. Counted while the page is open and in use"],
              ["AI cost", `$${amount(r.ai_cost_usd)}`, "Included in your plan"],
            ]} />
          </section>
          <div className="space-y-10">
            <section aria-labelledby="price"><h2 id="price" className="mb-2 text-lg font-bold">Price</h2>
              <Rows rows={[
                [`${r.plan}, list price`, `$${amount(r.plan_usd)}`, `For ${r.days} days, without tax`],
                ["A document", r.cost_per_document_usd === null ? "No documents yet" : `$${amount(r.cost_per_document_usd)}`, "The price divided by the documents read. It falls as you use more of the plan"],
              ]} />
            </section>
            <section aria-labelledby="estimated"><h2 id="estimated" className="mb-2 text-lg font-bold">Estimated</h2>
              <Rows rows={[
                ["Time saved", saved === null ? "Not yet" : `${saved < 0 ? "−" : ""}${hours(saved)}`],
                ["Value of that time", r.estimate_labour_usd === null ? "Needs an hourly cost" : money(r.estimate_labour_usd)],
                ["After the price", r.estimate_net_usd === null ? "Needs an hourly cost" : money(r.estimate_net_usd)],
                ["Pays for itself from", r.estimate_break_even_documents === null ? "Not yet known" : `${r.estimate_break_even_documents.toLocaleString("en-US")} a month`, "Documents, at your checking speed"],
              ]} />
            </section>
            <section aria-labelledby="assumptions" className="print:hidden"><h2 id="assumptions" className="mb-1 text-lg font-bold">Your assumptions</h2>
              <p className="mb-4 max-w-xl text-sm text-ink-soft">5 minutes is our starting guess, not a fact about you. Time yourself typing ten documents into your accounting software, and enter the average.</p>
              {allow("admin") ? <form key={`${r.manual_minutes}/${r.labour_usd_per_hour}`} className="flex max-w-xl flex-wrap items-start gap-4" onSubmit={(e) => { e.preventDefault(); save.submit(new FormData(e.currentTarget)); }}>
                <FormField label="Minutes to enter one by hand" error={save.fields.minutes_saved_per_doc}>{(a) => <input {...a} name="minutes" type="number" min={0} max={120} step="0.1" required defaultValue={plain(r.manual_minutes)} className="input !w-32" />}</FormField>
                <FormField label="Cost of an hour, US dollars" error={save.fields.labour_usd_per_hour}>{(a) => <input {...a} name="rate" type="number" min={0} max={1000} step="0.01" defaultValue={plain(r.labour_usd_per_hour)} className="input !w-32" />}</FormField>
                <div className="basis-full"><Button type="submit" kind="secondary" busy={save.busy}>Save assumptions</Button></div>
                {save.error != null && !Object.keys(save.fields).length && <Failed error={save.error} />}{save.done && <Notice tone="success">Saved. The report is up to date.</Notice>}
              </form> : <p className="text-ink-soft">{Number(r.manual_minutes)} minutes a document, {r.labour_usd_per_hour ? `$${amount(r.labour_usd_per_hour)} an hour` : "no hourly cost"}. Administrators can change these.</p>}
            </section>
          </div>
        </div>
        <p className="mt-10 max-w-3xl text-sm text-ink-soft">Not counted: scanning, chasing suppliers, setting up, and correcting mistakes later. “Right” means approved as read, so it is only as good as the checking. <Link className="link print:hidden" href="/app">Back to the overview</Link></p>
      </>)}
    </>
  );
}

function Rows({ rows }: { rows: [string, string, string?][] }) {
  return <dl>{rows.map(([k, v, note]) => <div key={k} className="grid grid-cols-[1fr_auto] items-baseline gap-x-4 border-b border-rule py-2.5"><dt>{k}</dt><dd className="text-right font-semibold tabular-nums">{v}</dd>{note && <dd className="text-sm text-ink-soft">{note}</dd>}</div>)}</dl>;
}
