import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SWRConfig } from "swr";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Connections, DocumentAccounting } from "@/components/accounting";
import type { Connection, Doc } from "@/lib/api";

let allowed = true;
vi.mock("@/components/session", () => ({ useSession: () => ({ allow: () => allowed }) }));
const connection = (over: Partial<Connection> = {}): Connection => ({ provider: "quickbooks", label: "QuickBooks Online", available: true, status: "active", company: "Test Company", companies: [], needs_account: true, account: "Office", tax: null, auto_send: false, connected_at: null, waiting: 0, sent: 0, failed: 0, ...over });

let answers: Record<string, unknown>;
const calls: { path: string; method: string; body: unknown }[] = [];
beforeEach(() => {
  allowed = true; calls.length = 0; answers = {};
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const path = String(url).replace("/api/v1", "");
    calls.push({ path, method: init.method ?? "GET", body: init.body ? JSON.parse(String(init.body)) : undefined });
    return new Response(JSON.stringify(answers[`${init.method ?? "GET"} ${path}`] ?? []), { headers: { "content-type": "application/json" } });
  }));
});
const show = (ui: React.ReactNode) => render(<SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>{ui}</SWRConfig>);

describe("accounting connections", () => {
  it("offers only what the installation has", async () => {
    answers["GET /accounting"] = [connection({ status: "none" }), connection({ provider: "xero", label: "Xero", status: "none", available: false })];
    show(<Connections enabled />);
    expect((await screen.findByRole("button", { name: "Connect QuickBooks Online" })).hasAttribute("disabled")).toBe(false);
    expect(screen.queryByText("Xero")).toBeNull();
  });

  it("asks for the account before anything can be sent", async () => {
    answers["GET /accounting"] = [connection({ status: "setup", account: null })];
    answers["GET /accounting/quickbooks/options"] = { accounts: [{ id: "7", name: "Office" }], taxes: [{ id: "5", name: "20% S" }] };
    show(<Connections enabled />);
    await userEvent.selectOptions(await screen.findByLabelText("Cost account"), "Office");
    expect(screen.queryByRole("button", { name: /earlier approved/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ account_id: "7", tax_id: "" }));
  });

  it("says so when the provider did not confirm the end of access", async () => {
    answers["GET /accounting"] = [connection()];
    answers["DELETE /accounting/quickbooks"] = { confirmed: false };
    show(<Connections enabled />);
    await userEvent.click(await screen.findByRole("button", { name: "Disconnect" }));
    answers["GET /accounting"] = [connection({ status: "none" })];
    await userEvent.click(screen.getAllByRole("button", { name: "Disconnect" }).at(-1)!);
    expect(await screen.findByText(/did not confirm/)).toBeTruthy();
  });
});

describe("accounting on a document", () => {
  const doc = { id: "d1", status: "approved" } as Doc;
  const failed = [{ provider: "xero", label: "Xero", status: "failed", message: "The period is closed", url: null, changed: false }];

  it("shows why it was not sent and tries again", async () => {
    answers["GET /documents/d1/accounting"] = failed;
    answers["POST /documents/d1/accounting"] = [{ ...failed[0], status: "pending", message: null }];
    show(<DocumentAccounting doc={doc} />);
    expect(await screen.findByText("The period is closed")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/waiting to be sent/)).toBeTruthy();
  });

  it("gives viewers no button", async () => {
    allowed = false;
    answers["GET /documents/d1/accounting"] = failed;
    show(<DocumentAccounting doc={doc} />);
    expect(await screen.findByText("The period is closed")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });
});
