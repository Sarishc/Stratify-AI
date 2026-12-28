import type { DocRow } from "./api";

/** Amounts stay strings from the database to the screen; nothing is rounded through a float. */
export function amount(value: string | null | undefined, currency?: string | null): string {
  if (value === null || value === undefined || value === "") return "";
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value);
  if (!m) return currency ? `${value} ${currency}` : value;
  const frac = (m[3] ?? "").replace(/0+$/, "").padEnd(2, "0");
  const text = `${m[1] ? "\u2212" : ""}${m[2]!.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${frac}`;
  return currency ? `${text} ${currency}` : text;
}

export function plain(value: string | null | undefined): string {
  return value ? value.replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "") : "";
}

/** Money for an editable field: no grouping, at least two decimals. */
export function editable(value: string | null | undefined): string {
  const p = plain(value);
  if (!p) return "";
  const [whole, cents = ""] = p.split(".");
  return `${whole}.${cents.padEnd(2, "0")}`;
}

export function seconds(s: number): string {
  return s < 0.1 ? "Under 0.1 seconds" : `${s.toFixed(s < 10 ? 1 : 0)} seconds`;
}

export function day(iso: string | null | undefined): string {
  if (!iso) return "";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(Date.UTC(y!, m! - 1, d!)).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
}

export const moment = (iso: string) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
export const percent = (v: number | null | undefined, digits = 0) => (v === null || v === undefined ? "Not enough data" : `${(v * 100).toFixed(digits)}%`);
export const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;

export const TYPES: Record<string, string> = {
  invoice: "Invoice", receipt: "Receipt", purchase_order: "Purchase order", credit_note: "Credit note",
  bank_statement: "Bank statement", financial_report: "Financial report", other: "Other",
};
export const STATUS: Record<DocRow["status"], string> = {
  queued: "Waiting to be read", processing: "Being read", needs_review: "Needs review", ready: "Ready to approve",
  approved: "Approved", rejected: "Rejected", failed: "Could not be read",
};
export const ISSUES: Record<string, string> = {
  total_mismatch: "Total does not add up", line_items_mismatch: "Lines do not match the subtotal", line_math: "Line does not multiply out",
  missing_field: "Required value missing", duplicate: "Possible duplicate", ambiguous_date: "Date can be read two ways",
  low_confidence: "Hard to read", unsupported_type: "Type not extracted", unknown_type: "Type not recognized",
  type_disagreement: "Readers disagree on the type", readers_disagree: "Readers disagree",
  second_look: "Text and picture differ", embedded_data: "Stored data differs from the page", unproven_total: "Total not confirmed", untaxed: "Tax rate printed, no tax read",
  terms_mismatch: "Terms and due date differ", same_number: "Same number twice", photographed_receipt: "Photographed receipt", ai_unavailable: "AI check unavailable",
  ai_value_discarded: "AI suggestion discarded", due_before_issue: "Due before it was issued", future_date: "Dated in the future",
  high_tax: "Unusually high tax", negative_total: "Negative total", zero_total: "Total is zero",
};
export const issueName = (code: string) => ISSUES[code] ?? code.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());

/** Only paths inside the application, so a crafted link cannot send someone elsewhere after signing in. */
export const safeNext = (next: string | null) => (next && /^\/app(?:[/?]|$)/.test(next) ? next : "/app");
