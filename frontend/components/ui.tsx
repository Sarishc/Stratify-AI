"use client";
import { X } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, useState, type ComponentProps, type ReactNode } from "react";
import { ApiError, message } from "@/lib/api";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

const KINDS = {
  primary: "bg-carbon text-white hover:bg-carbon-deep",
  secondary: "bg-white text-ink border border-field hover:bg-paper",
  danger: "bg-pencil text-white hover:bg-[#8f1d17]",
  quiet: "text-carbon hover:bg-carbon-wash",
};
type Kind = keyof typeof KINDS;
const button = (kind: Kind, small?: boolean) =>
  cx("inline-flex items-center justify-center gap-2 rounded-sm font-semibold no-underline transition-colors disabled:opacity-55 disabled:cursor-not-allowed",
    small ? "min-h-9 px-3 text-sm" : "min-h-11 px-4.5", KINDS[kind]);

export function Button({ kind = "primary", small, busy, className, children, ...p }: ComponentProps<"button"> & { kind?: Kind; small?: boolean; busy?: boolean }) {
  return (
    <button type="button" {...p} disabled={p.disabled || busy} aria-busy={busy || undefined} className={cx(button(kind, small), className)}>
      {children}{busy && <span className="sr-only"> (working)</span>}
    </button>
  );
}

export function ButtonLink({ kind = "primary", small, className, ...p }: ComponentProps<typeof Link> & { kind?: Kind; small?: boolean }) {
  return <Link {...p} className={cx(button(kind, small), className as string)} />;
}

/** A label, its control and its error, tied together for screen readers. */
export function FormField({ label, hint, error, children }: {
  label: string; hint?: ReactNode; error?: string; children: (a: { id: string; "aria-describedby"?: string; "aria-invalid"?: boolean }) => ReactNode;
}) {
  const id = useId();
  const described = cx(hint ? `${id}-h` : "", error ? `${id}-e` : "");
  return (
    <div>
      <label htmlFor={id} className="mb-1 block font-semibold">{label}</label>
      {hint && <p id={`${id}-h`} className="mb-1.5 text-sm text-ink-soft">{hint}</p>}
      {children({ id, "aria-describedby": described || undefined, "aria-invalid": error ? true : undefined })}
      {error && <p id={`${id}-e`} className="mt-1 text-sm font-semibold text-pencil">{error}</p>}
    </div>
  );
}

export function Notice({ tone = "info", children, className }: { tone?: "info" | "error" | "success" | "query"; children: ReactNode; className?: string }) {
  const look = {
    info: "bg-carbon-wash border-carbon", error: "bg-pencil-wash border-pencil",
    success: "bg-tick-wash border-tick", query: "bg-query-wash border-query",
  }[tone];
  return <div role={tone === "error" ? "alert" : "status"} className={cx("border-l-4 px-4 py-3", look, className)}>{children}</div>;
}

export function Failed({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <Notice tone="error">
      <p>{message(error)}</p>
      {retry && <button type="button" className="link mt-1 font-semibold" onClick={retry}>Try again</button>}
    </Notice>
  );
}

export function Loading({ what }: { what: string }) {
  return <p role="status" className="py-10 text-ink-soft">Loading {what}…</p>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="bg-paper px-6 py-10">
      <p className="display text-xl">{title}</p>
      <div className="mt-2 max-w-prose text-ink-soft">{children}</div>
    </div>
  );
}

/** The browser's own modal dialog: focus stays inside, Escape closes it, and focus returns afterwards. */
export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
    return () => d?.close();
  }, []);
  return (
    <dialog ref={ref} aria-labelledby={id} onCancel={(e) => { e.preventDefault(); onClose(); }}
      className="m-auto w-[min(32rem,calc(100vw-2rem))] rounded bg-white p-6 text-ink">
      <div className="mb-4 flex items-start justify-between gap-4">
        <h2 id={id} className="display text-xl">{title}</h2>
        <button type="button" onClick={onClose} aria-label="Close" className="-mr-2 -mt-1 grid size-9 place-items-center rounded-sm hover:bg-paper"><X size={20} aria-hidden /></button>
      </div>
      {children}
    </dialog>
  );
}

/** A wide table that scrolls sideways on its own, by touch or keyboard, without widening the page. */
export function Scroll({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return <div role="region" aria-label={label} tabIndex={0} className={cx("relative overflow-x-auto", className)}>{children}</div>;
}

/** Asks before anything that cannot be undone, and shows the failure in place if it does not work. */
export function Confirm({ title, children, action, danger = true, run, onClose }: {
  title: string; children: ReactNode; action: string; danger?: boolean; run: () => Promise<unknown>; onClose: () => void;
}) {
  const { submit, busy, error } = useAction(async () => { await run(); onClose(); });
  return (
    <Dialog title={title} onClose={onClose}>
      <div className="space-y-3">{children}{error != null && <Failed error={error} />}</div>
      <div className="mt-6 flex justify-end gap-3">
        <Button kind="secondary" onClick={onClose}>Cancel</Button>
        <Button kind={danger ? "danger" : "primary"} busy={busy} onClick={() => submit()}>{action}</Button>
      </div>
    </Dialog>
  );
}

/** Runs one request at a time and keeps its outcome. */
export function useAction<A extends unknown[]>(fn: (...a: A) => Promise<unknown>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState(false);
  const running = useRef(false);
  const submit = async (...a: A) => {
    if (running.current) return;
    running.current = true;
    setBusy(true); setError(null); setDone(false);
    try { await fn(...a); setDone(true); } catch (e) { setError(e); } finally { running.current = false; setBusy(false); }
  };
  return { submit, busy, error, done, fields: error instanceof ApiError ? error.fields : {} as Record<string, string> };
}

/** A checker's tick, drawn once. */
export function Tick({ className, draw }: { className?: string; draw?: boolean }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={cx("inline-block size-5 shrink-0 text-tick", className)} fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3.5 13.5c2 1.4 3.6 3.2 5 5.6C11 13 14.8 8 20.5 4.4" pathLength={1} strokeDasharray={draw ? 1 : undefined} className={draw ? "animate-draw" : undefined} />
    </svg>
  );
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-2.5", className)}>
      <svg viewBox="0 0 32 32" aria-hidden className="size-7"><rect width="32" height="32" rx="5" fill="currentColor" /><path d="M7 9h18M7 14h11M7 19h7" stroke="#bccfb6" strokeWidth="2.4" strokeLinecap="round" /><path d="M13 21.5l4 4 9-12" fill="none" stroke="#fff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" /></svg>
      <span className="display text-lg">Stratify AI</span>
    </span>
  );
}
