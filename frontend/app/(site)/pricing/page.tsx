import type { Metadata } from "next";
import { PlanTable } from "@/components/plans";
import { PageTitle } from "@/components/site";

export const metadata: Metadata = { title: "Pricing" };

const QUESTIONS = [
  ["What counts as a document?", "One uploaded file, however many pages it has. Uploading the identical file again is free. Deleting a document does not return it to your allowance."],
  ["What happens at the limit?", "Uploads stop until the next calendar month or until you move to a larger plan. There are no overage charges."],
  ["What happens after the trial?", "You move to the Free plan. Your documents stay, and nothing is charged, because we never asked for a card."],
  ["Can I cancel?", "Yes, from the billing page. You keep the plan until the end of the period you paid for."],
] as const;

export default function Pricing() {
  return (
    <>
      <PageTitle title="Priced by the document, with no surprise charges">Every account starts with 14 days of Growth features and 100 documents.</PageTitle>
      <div className="mx-auto max-w-6xl px-5 py-10">
        <PlanTable />
        <h2 className="display mt-16 text-2xl">Questions about billing</h2>
        <dl className="mt-4 grid gap-x-12 md:grid-cols-2">
          {QUESTIONS.map(([q, a]) => <div key={q} className="border-t border-rule py-5"><dt className="font-bold">{q}</dt><dd className="mt-1 text-ink-soft">{a}</dd></div>)}
        </dl>
      </div>
    </>
  );
}
