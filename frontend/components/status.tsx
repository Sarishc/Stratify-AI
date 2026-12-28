import type { DocRow } from "@/lib/api";
import { STATUS } from "@/lib/format";
import { cx, Tick } from "./ui";

/** Status by word and mark, never by colour alone. */
export function Status({ status }: { status: DocRow["status"] }) {
  const look = { approved: "text-tick", ready: "text-carbon", needs_review: "text-query", failed: "text-pencil", rejected: "text-ink-soft", queued: "text-ink-soft", processing: "text-ink-soft" }[status];
  return (
    <span className={cx("inline-flex items-center gap-1.5 whitespace-nowrap font-semibold", look)}>
      {status === "approved" ? <Tick className="size-4" /> : <span aria-hidden className="w-4 text-center font-bold">{{ needs_review: "?", failed: "!", rejected: "×", ready: "•", queued: "…", processing: "…" }[status]}</span>}
      <span>{STATUS[status]}</span>
    </span>
  );
}
