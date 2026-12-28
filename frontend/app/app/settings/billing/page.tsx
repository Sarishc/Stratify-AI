"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";
import { PlanTable } from "@/components/plans";
import { useSession } from "@/components/session";
import { Heading } from "@/components/shell";
import { Button, Failed, Loading, Notice, useAction } from "@/components/ui";
import { api, useApi, type Billing as Info } from "@/lib/api";
import { count, day } from "@/lib/format";

export default function Page() { return <Suspense fallback={<Loading what="billing" />}><Billing /></Suspense>; }

const SUBSCRIBED = ["active", "trialing", "past_due", "unpaid", "incomplete"];

function Billing() {
  const { allow } = useSession();
  const back = useSearchParams().get("checkout");
  const { data: b, error, mutate } = useApi<Info>("/billing", { refreshInterval: (d) => (back === "success" && d && !SUBSCRIBED.includes(d.subscription_status) ? 2000 : 0) });
  const go = useAction(async (path: string, body?: object) => { location.assign((await api<{ url: string }>(path, { method: "POST", body })).url); });
  // Stripe's message normally arrives first. If it does not, ask once instead of leaving someone who paid waiting.
  const waiting = back === "success" && !!b && !SUBSCRIBED.includes(b.subscription_status);
  useEffect(() => {
    if (!waiting) return;
    const t = setTimeout(() => void api("/billing/refresh", { method: "POST" }).then(() => mutate()).catch(() => undefined), 8000);
    return () => clearTimeout(t);
  }, [waiting, mutate]);
  if (error) return <Failed error={error} retry={() => mutate()} />;
  if (!b) return <Loading what="billing" />;
  const subscribed = SUBSCRIBED.includes(b.subscription_status);
  const owner = allow("owner");
  return (
    <>
      <Heading title="Billing" />
      {b.test_mode && b.configured && <Notice tone="query" className="mb-5">Test mode: no real card is charged.</Notice>}
      {back === "success" && <Notice tone="success" className="mb-5">{subscribed ? `Thank you. You are on the ${b.plan_name} plan.` : "Payment received. Your plan changes as soon as Stripe confirms it, usually within a minute."}</Notice>}
      {back === "cancelled" && !subscribed && <Notice className="mb-5">Checkout was closed. Nothing was charged.</Notice>}
      {b.subscription_status === "past_due" && <Notice tone="error" className="mb-5">Your last payment did not go through. Update your card to keep the {b.plan_name} plan.</Notice>}
      {["unpaid", "incomplete"].includes(b.subscription_status) && <Notice tone="error" className="mb-5">Payment is outstanding, so your account is limited to the Free plan. Update your card to restore it.</Notice>}
      <dl className="mb-6 grid max-w-xl grid-cols-[auto_1fr] gap-x-6 gap-y-2">
        <dt className="text-ink-soft">Plan</dt><dd className="font-semibold">{b.plan_name}{b.plan === "trial" && b.trial_ends_at && `, until ${day(b.trial_ends_at)}`}</dd>
        <dt className="text-ink-soft">This month</dt><dd>{b.documents_used.toLocaleString("en-US")} of {count(b.documents_limit, "document")}</dd>
        {subscribed && b.current_period_end && <><dt className="text-ink-soft">{b.cancel_at_period_end ? "Ends on" : "Renews on"}</dt><dd>{day(b.current_period_end)}</dd></>}
      </dl>
      {b.documents_used >= b.documents_limit && <Notice tone="query" className="mb-5">You have used this month&apos;s documents. Uploads start again on the first of next month, or when you move to a larger plan.</Notice>}
      {go.error != null && <div className="mb-5"><Failed error={go.error} /></div>}
      {!owner ? <p className="text-ink-soft">Only the owner can change the plan.</p>
        : subscribed && b.has_customer ? <><p className="mb-3 max-w-xl text-ink-soft">Change plan, update your card, download receipts or cancel on Stripe&apos;s secure page.</p><Button busy={go.busy} onClick={() => go.submit("/billing/portal")}>Manage subscription</Button></>
          : b.configured ? <PlanTable current={b.plan} busy={go.busy} choose={(plan, interval) => go.submit("/billing/checkout", { plan, interval })} />
            : <Notice>Online payment is not set up on this installation. <a className="link" href="/contact">Contact us</a> to change plan.</Notice>}
    </>
  );
}
