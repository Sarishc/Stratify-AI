"use client";
import { useState } from "react";
import { useApi, type Plans } from "@/lib/api";
import { Button, ButtonLink, cx, Failed, Loading, Scroll } from "./ui";

/** The plans the API enforces, so the page can never advertise something else. */
export function PlanTable({ current, choose, busy }: { current?: string; choose?: (plan: string, interval: "monthly" | "annual") => void; busy?: boolean }) {
  const [annual, setAnnual] = useState(false);
  const { data, error, mutate } = useApi<Plans>("/plans");
  if (error) return <Failed error={error} retry={() => mutate()} />;
  if (!data) return <Loading what="plans" />;
  return (
    <div>
      <fieldset className="mb-4 flex gap-6">
        <legend className="sr-only">Billing period</legend>
        {[["Pay monthly", false], ["Pay yearly, two months free", true]].map(([label, v]) => (
          <label key={String(label)} className="flex min-h-11 items-center gap-2"><input type="radio" name="interval" className="size-4.5 accent-carbon" checked={annual === v} onChange={() => setAnnual(v as boolean)} />{label}</label>
        ))}
      </fieldset>
      <Scroll label="Plans">
        <table className="data min-w-3xl">
          <thead><tr><th scope="col">Plan</th><th scope="col" className="num">Price</th><th scope="col" className="num">Documents a month</th><th scope="col" className="num">People</th><th scope="col">{data.accounting.length > 0 && "Accounting, "}API and webhooks</th><th scope="col"><span className="sr-only">Choose</span></th></tr></thead>
          <tbody>
            {data.plans.map((p) => (
              <tr key={p.id} className={cx(p.id === "growth" && !current && "bg-paper", current === p.id && "bg-paper")}>
                <th scope="row" className="!border-b !border-rule !px-3 !py-4 !text-lg !text-ink"><span className="display">{p.name}</span></th>
                <td className="num !py-4 text-lg font-semibold">{p.monthly_usd === 0 ? "$0" : annual ? `$${p.annual_usd.toLocaleString("en-US")} a year` : `$${p.monthly_usd} a month`}</td>
                <td className="num !py-4">{p.documents.toLocaleString("en-US")}</td><td className="num !py-4">{p.seats}</td>
                <td className="!py-4">{p.integrations ? "Included" : "Not included"}</td>
                <td className="!py-3 text-right">
                  {!choose ? <ButtonLink href="/register" kind={p.id === "growth" ? "primary" : "secondary"} small>Start trial</ButtonLink>
                    : current === p.id ? <span className="font-semibold">Your plan</span>
                      : p.id !== "free" && <Button small busy={busy} onClick={() => choose(p.id, annual ? "annual" : "monthly")}>Choose {p.name}</Button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Scroll>
      <p className="mt-3 text-sm text-ink-soft">{data.accounting.length > 0 ? `Accounting connects to ${data.accounting.join(", ")}. ` : "Direct accounting connections are not offered yet; every plan exports Excel, CSV and JSON. "}Prices in US dollars, before tax. More than {Math.max(...data.plans.map((p) => p.documents)).toLocaleString("en-US")} documents a month? <a className="link" href="/contact">Contact us</a>.</p>
    </div>
  );
}
