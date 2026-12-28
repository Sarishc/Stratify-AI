"use client";
import { useState } from "react";
import type { Metrics } from "@/lib/api";
import { count, day } from "@/lib/format";

/** Documents received per day. Long periods are grouped into weeks so bars stay readable. */
export function DailyChart({ days }: { days: Metrics["daily"] }) {
  const [at, setAt] = useState<number | null>(null);
  const size = days.length > 100 ? 7 : days.length > 40 ? 3 : 1;
  const groups = Array.from({ length: Math.ceil(days.length / size) }, (_, i) => days.slice(i * size, (i + 1) * size)).map((g) => ({
    from: g[0]!.day, to: g.at(-1)!.day, received: g.reduce((n, d) => n + d.received, 0), failed: g.reduce((n, d) => n + d.failed, 0) }));
  const max = Math.max(1, ...groups.map((g) => g.received));
  const g = at === null ? null : groups[at];
  const say = (x: (typeof groups)[number]) => `${x.from === x.to ? day(x.from) : `${day(x.from)} to ${day(x.to)}`}: ${count(x.received, "document")}${x.failed ? `, ${x.failed} could not be read` : ""}`;
  return (
    <figure className="mb-4">
      <div className="flex h-32 items-end gap-0.5 border-b-2 border-ink" onMouseLeave={() => setAt(null)} role="img"
        aria-label={`Documents received per ${size === 1 ? "day" : `${size} days`}. Highest: ${max}. Total: ${groups.reduce((n, x) => n + x.received, 0)}.`}>
        {groups.map((x, i) => (
          <div key={x.from} onMouseEnter={() => setAt(i)} className="flex h-full min-w-0 grow flex-col justify-end hover:bg-paper">
            {x.failed > 0 && <div className="mb-px bg-pencil" style={{ height: `${(x.failed / max) * 100}%` }} />}
            {x.received - x.failed > 0 && <div className="bg-carbon" style={{ height: `${((x.received - x.failed) / max) * 100}%` }} />}
          </div>
        ))}
      </div>
      <figcaption className="mt-1.5 flex justify-between gap-4 text-sm text-ink-soft" aria-hidden>
        {g ? <span>{say(g)}</span> : <><span>{day(days[0]?.day)}</span><span>Most in one {size === 1 ? "day" : "bar"}: {max}</span><span>{day(days.at(-1)?.day)}</span></>}
      </figcaption>
    </figure>
  );
}
