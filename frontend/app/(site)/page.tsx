import Link from "next/link";
import { SampleReading } from "@/components/sample";
import { ButtonLink } from "@/components/ui";

const CHECKS = [
  ["Does it add up?", "Lines against the subtotal, then discount, tax and shipping against the total. The difference is shown to the cent."],
  ["Have you seen it before?", "The same vendor, number and amount in a different file is held back before it can be paid twice."],
  ["Is anything missing?", "A blank stays blank and is flagged. Stratify does not fill in a value it could not find."],
  ["Can it be read two ways?", "03/04/2026 is April or March depending on who sent it. When the page does not settle it, you are asked."],
] as const;

export default function Home() {
  return (
    <>
      <section className="bg-paper">
        <div className="mx-auto max-w-6xl px-5 pb-14 pt-8 sm:pt-12">
          <h1 className="display max-w-4xl text-[2.1rem] sm:text-5xl lg:text-[3.5rem]">Invoices read, added up and checked before they reach your books</h1>
          <div className="mb-10 mt-5 flex flex-wrap items-end gap-x-10 gap-y-5">
            <p className="max-w-xl text-lg">Stratify types up invoices, receipts and purchase orders, then checks them the way a careful bookkeeper would. You approve the result and export it.</p>
            <div className="flex flex-wrap items-center gap-3">
              <ButtonLink href="/register">Start 14-day free trial</ButtonLink>
              <span className="text-sm text-ink-soft">No card needed</span>
            </div>
          </div>
          <SampleReading />
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-5 py-16">
        <h2 className="display max-w-2xl text-3xl">Four questions asked of every document</h2>
        <dl className="mt-8 grid gap-x-12 sm:grid-cols-2">
          {CHECKS.map(([q, a]) => (
            <div key={q} className="border-t border-rule py-5">
              <dt className="text-lg font-bold">{q}</dt>
              <dd className="mt-1 max-w-md text-ink-soft">{a}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="bg-ink text-white">
        <div className="mx-auto grid max-w-6xl gap-8 px-5 py-14 md:grid-cols-[1.2fr_1fr] md:items-end">
          <div>
            <h2 className="display text-3xl">Nothing is approved without a person</h2>
            <p className="mt-3 max-w-xl text-paper-deep">Each value sits beside the page it came from. Corrections keep the original reading, the name of whoever changed it, and the time. Stratify cannot make a payment.</p>
          </div>
          <p><Link href="/product" className="font-semibold underline underline-offset-4">See how a document moves through Stratify</Link></p>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-5 py-16">
        <h2 className="display text-3xl">Try it on last month&apos;s invoices</h2>
        <p className="mt-3 max-w-2xl text-ink-soft">The trial includes 100 documents. Upload a few you have already booked and compare: that is a better test than any accuracy figure we could print here.</p>
        <div className="mt-6 flex flex-wrap gap-3"><ButtonLink href="/register">Start free trial</ButtonLink><ButtonLink href="/pricing" kind="secondary">See pricing</ButtonLink></div>
      </section>
    </>
  );
}
