import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SWRConfig } from "swr";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Review } from "@/components/review";
import type { Doc, Role } from "@/lib/api";

let role: Role = "reviewer";
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/components/session", () => ({ useSession: () => ({ allow: (r: Role) => ["viewer", "reviewer", "admin", "owner"].indexOf(role) >= ["viewer", "reviewer", "admin", "owner"].indexOf(r) }) }));

const field = (name: string, label: string, value: string | null, extra = {}) => ({ name, label, value, type: name === "total" ? "money" : "text", required: true, confidence: "0.95", page: 1, bbox: [0.1, 0.1, 0.2, 0.2], corrected: false, extracted_value: value, ...extra });
const doc = (over = {}) => ({
  id: "d1", version: 3, status: "needs_review", original_filename: "a.pdf", mime_type: "application/pdf", page_count: 1, vendor_name: "Delmar", invoice_number: "INV-1",
  doc_type: "invoice", line_items: [{ description: "Box", quantity: "2.0000", unit_price: "5.0000", amount: "10.0000" }], created_at: "2026-01-02T10:00:00Z", uploaded_by: "Robin", assigned_to: null, duplicate_of: null,
  reviewed_by: null, reviewed_at: null, rejection_reason: null, error_message: null, processing_ms: 40, extractor: "rules-1",
  fields: [field("vendor_name", "Vendor", "Delmar"), field("total", "Total", "834.4800", { confidence: "0.5000" })],
  issues: [{ code: "total_mismatch", field: "total", message: "They differ by 9.00.", severity: "review" }], ...over }) as unknown as Doc;

let current: Doc;
let respond: (path: string, init: RequestInit) => Response | undefined;
const calls: { path: string; method: string; body: unknown }[] = [];
const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "content-type": "application/json" } });

beforeEach(() => {
  role = "reviewer"; current = doc(); calls.length = 0; respond = () => undefined;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const path = String(url).replace("/api/v1", "");
    calls.push({ path, method: init.method ?? "GET", body: init.body ? JSON.parse(String(init.body)) : undefined });
    return respond(path, init) ?? (/\/(history|accounting)$/.test(path) || path === "/members" ? json([]) : json(current));
  }));
});
const open = async () => { render(<SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}><Review id="d1" /></SWRConfig>); await screen.findByLabelText(/^Total/); };
const sent = (method: string) => calls.filter((c) => c.method === method);

describe("review workspace", () => {
  it("marks the place on the page when a value is selected", async () => {
    await open();
    expect(screen.queryByTestId("evidence")).toBeNull();
    await userEvent.click(screen.getByLabelText(/^Total/));
    expect(screen.getByTestId("evidence")).toBeTruthy();
  });

  it("sends only what changed, with the version it was based on", async () => {
    await open();
    respond = (p, i) => (i.method === "PATCH" ? json((current = doc({ version: 4, status: "ready", issues: [] }))) : undefined);
    const total = screen.getByLabelText(/^Total/);
    await userEvent.clear(total); await userEvent.type(total, "843.48");
    expect((screen.getByRole("button", { name: "Approve" }) as HTMLButtonElement).disabled).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(sent("PATCH")).toHaveLength(1));
    expect(sent("PATCH")[0]!.body).toEqual({ version: 3, fields: { total: "843.48" }, line_items: null });
    await waitFor(() => expect(screen.queryByText(/to settle/)).toBeNull());
  });

  it("asks before approving a document that still has questions", async () => {
    await open();
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(sent("POST")).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: "Approve anyway", hidden: true }));
    await waitFor(() => expect(sent("POST")[0]!.body).toEqual({ version: 3, acknowledge_issues: true }));
  });

  it("explains a conflict and keeps what was typed until the person decides", async () => {
    await open();
    respond = (p, i) => (i.method === "PATCH" ? json({ error: { code: "stale", message: "Changed." } }, 409) : undefined);
    const total = screen.getByLabelText(/^Total/) as HTMLInputElement;
    await userEvent.clear(total); await userEvent.type(total, "1.00");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await screen.findByText(/Someone else changed this document/);
    expect(total.value).toBe("1.00");
  });

  it("gives a viewer no way to change anything", async () => {
    role = "viewer";
    await open();
    expect((screen.getByLabelText(/^Total/) as HTMLInputElement).readOnly).toBe(true);
    for (const name of ["Approve", "Reject", "Comment", "Delete document", "Read again", "Add line"]) expect(screen.queryByRole("button", { name })).toBeNull();
  });

  it("shows text from a document as text, not as markup", async () => {
    current = doc({ vendor_name: "<img src=x onerror=alert(1)>" });
    await open();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("<img src=x onerror=alert(1)>");
    expect(document.querySelector("h1 img")).toBeNull();
  });
});
