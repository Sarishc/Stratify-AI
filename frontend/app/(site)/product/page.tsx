import type { Metadata } from "next";
import { PageTitle } from "@/components/site";
import { ButtonLink } from "@/components/ui";

export const metadata: Metadata = { title: "How it works" };

const STEPS = [
  ["Add documents", "Drop in up to 20 files at a time, or send them through the API. PDF, JPG, PNG, Excel and CSV files up to 20 MB. The same file sent twice is recognized and not counted again."],
  ["Stratify reads them", "It works out whether the document is an invoice, receipt, purchase order or credit note, and copies out the vendor, numbers, dates, currency, amounts and line items. Scans and photos go through text recognition first."],
  ["The checks run", "Arithmetic, missing values, duplicates, unclear dates and hard-to-read text. A document with nothing to question is marked ready. The rest are marked for review with the reason written out."],
  ["You review", "The page is on one side and the values on the other. Select a value to see where it was read. Correct it, comment, assign it to a colleague, approve it or reject it."],
  ["You take the data out", "Download approved records as Excel, CSV or JSON, pull them through the API, or have a webhook tell your system when something is approved."],
] as const;

export default function Product() {
  return (
    <>
      <PageTitle title="From a pile of invoices to records you can stand behind">Five steps. Yours is the fourth.</PageTitle>
      <div className="mx-auto max-w-6xl px-5 py-12">
        <ol className="max-w-3xl">
          {STEPS.map(([title, text], i) => (
            <li key={title} className="grid grid-cols-[3rem_1fr] border-b border-rule py-6 last:border-0">
              <span className="display text-3xl text-carbon" aria-hidden>{i + 1}</span>
              <div><h2 className="text-xl font-bold">{title}</h2><p className="mt-1 text-ink-soft">{text}</p></div>
            </li>
          ))}
        </ol>
        <h2 className="display mt-14 text-2xl">What it does not do yet</h2>
        <ul className="mt-4 max-w-3xl list-disc space-y-2 pl-5">
          <li>Bank statements and financial reports are recognized and stored, but their contents are not extracted.</li>
          <li>Connections to QuickBooks Online, Xero and Google Sheets are built but not yet confirmed with those services. Until yours is offered in Settings, use the Excel or CSV export, the API or webhooks.</li>
          <li>Handwriting is not supported. Printed text works best in English; other European number and date formats are understood.</li>
          <li>Poor scans lose some line items. They are sent to review, not passed as correct.</li>
        </ul>
        <ButtonLink href="/register" className="mt-10">Start free trial</ButtonLink>
      </div>
    </>
  );
}
