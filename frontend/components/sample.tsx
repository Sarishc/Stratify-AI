"use client";
import { useState } from "react";
import sample from "@/lib/sample.json";
import { amount, day } from "@/lib/format";
import { cx, Tick } from "./ui";

const MONEY = ["subtotal", "tax", "total"];
const show = (name: string, v: string) => (MONEY.includes(name) ? amount(v) : name.endsWith("date") ? day(v) : v);

/** The real engine's reading of a sample invoice (backend/evals/sample.py). Pointing at a value shows where it was read. */
export function SampleReading() {
  const [active, setActive] = useState("total");
  const field = sample.fields.find((f) => f.name === active)!;
  const [x0, y0, x1, y1] = field.bbox as [number, number, number, number];
  const issue = sample.issues[0]!;
  const wrong = active === issue.field;
  return (
    <figure className="grid gap-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:gap-10">
      <div className="relative self-start overflow-hidden bg-white shadow-[0_1px_0_var(--color-rule),0_18px_40px_-24px_rgb(20_48_74/0.55)]" style={{ aspectRatio: "1105 / 720" }}>
        <img src="/sample-invoice.png" alt="A sample invoice from Delmar Packaging for 834.48 US dollars" width={1105} height={1430} className="block w-full" />
        <span aria-hidden className={cx("absolute transition-all duration-300 ease-out", wrong ? "rounded-[50%] border-[3px] border-pencil" : "border-b-[3px] border-carbon bg-carbon/12")}
          style={{ left: `${x0 * 100 - (wrong ? 1.6 : 0.3)}%`, top: `${(y0 * 1430 / 720) * 100 - (wrong ? 1.8 : 0.4)}%`, width: `${(x1 - x0) * 100 + (wrong ? 3.2 : 0.6)}%`, height: `${((y1 - y0) * 1430 / 720) * 100 + (wrong ? 3.6 : 0.8)}%` }} />
      </div>
      <div>
        <ul className="border-t-2 border-ink">
          {sample.fields.filter((f) => f.name !== "currency").map((f) => {
            const bad = f.name === issue.field;
            return (
              <li key={f.name} className="border-b border-rule">
                <button type="button" aria-pressed={active === f.name} onClick={() => setActive(f.name)} onMouseEnter={() => setActive(f.name)} onFocus={() => setActive(f.name)}
                  className={cx("flex min-h-10 w-full items-center gap-3 px-2 py-1.5 text-left", active === f.name && "bg-white")}>
                  <span className="w-34 shrink-0 text-sm text-ink-soft">{f.label}</span>
                  <span className={cx("grow font-semibold", MONEY.includes(f.name) && "text-right tabular-nums", bad && "text-pencil")}>{show(f.name, f.value)}</span>
                  {bad ? <span className="w-5 text-center font-bold text-pencil"><span aria-hidden>?</span><span className="sr-only">does not add up</span></span>
                    : <span className="w-5"><Tick draw className="size-4.5" /><span className="sr-only">found on the page</span></span>}
                </button>
              </li>
            );
          })}
        </ul>
        <p className="mt-4 border-l-4 border-pencil bg-pencil-wash px-4 py-3">{issue.message}</p>
        <figcaption className="mt-3 text-sm text-ink-soft">An invented invoice, read by Stratify&apos;s own engine. Point at a value to see where it was found.</figcaption>
      </div>
    </figure>
  );
}
