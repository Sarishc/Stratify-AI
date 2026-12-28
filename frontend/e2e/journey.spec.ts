import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { address, call, linkFor, PASSWORD, signUp, stranger, stripeEvent, uploadAndOpen } from "./helpers";

test("a new customer goes from the landing page to an exported record, then deletes it", async ({ page, browser }) => {
  let id = "";
  await test.step("landing page to a confirmed account with an organization", async () => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.getByRole("link", { name: /start .*free trial/i }).first().click();
    await expect(page).toHaveURL(/register/);
    await signUp(page);
    await expect(page.getByText("No documents yet").or(page.getByRole("button", { name: "Use a sample invoice" })).first()).toBeVisible();
  });
  const org = await page.evaluate(() => localStorage.getItem("stratify.org")!);

  await test.step("upload an invoice and read it with the real engine", async () => {
    id = await uploadAndOpen(page, "misprinted.pdf");
    await expect(page.getByLabel(/^Vendor/)).toHaveValue("Delmar Packaging");
    await expect(page.getByLabel(/^Document number/)).toHaveValue("INV-40718");
    await expect(page.getByLabel(/^Total/)).toHaveValue("834.48");
    await expect(page.getByText(/difference 9\.00/)).toBeVisible();
  });

  await test.step("see where the value was read", async () => {
    await page.getByLabel(/^Total/).focus();
    const mark = await page.getByTestId("evidence").boundingBox();
    const sheet = await page.getByAltText(/^Page 1/).boundingBox();
    // The total is printed at the lower right of this invoice.
    expect(mark!.x).toBeGreaterThan(sheet!.x + sheet!.width / 2);
    expect(await page.getByAltText(/^Page 1/).evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(500);
  });

  await test.step("correct the value and approve", async () => {
    await page.getByLabel(/^Total/).fill("843.48");
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page.getByText("Ready to approve")).toBeVisible();
    await expect(page.getByText("Read as: 834.48")).toBeVisible();
    await page.getByRole("button", { name: "Approve", exact: true }).click();
    await expect(page.getByText("Approved", { exact: true })).toBeVisible();
    await expect(page.getByText(/Changed .*total/i)).toBeVisible();
  });

  await test.step("find it by search, vendor, and question", async () => {
    await page.goto("/app/documents");
    await page.getByLabel("Search", { exact: true }).fill("40718");
    await page.getByRole("button", { name: "Search" }).click();
    await expect(page.getByRole("link", { name: "Delmar Packaging" })).toBeVisible();
    await page.goto("/app/vendors");
    await expect(page.getByRole("row", { name: /Delmar Packaging.*843\.48/ })).toBeVisible();
    await page.goto("/app/ask");
    await page.getByLabel("Your question").fill("How much did we spend with Delmar Packaging in 2026?");
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(page.getByRole("cell", { name: "843.48 USD" })).toBeVisible();
  });

  await test.step("the overview counts it, and counts the correction against accuracy", async () => {
    await page.goto("/app");
    await expect(page.getByText(/1 read, 0 could not be read/)).toBeVisible();
    await expect(page.getByText(/values were approved unchanged/)).not.toContainText("0 of");
    await expect(page.getByText("0%", { exact: true })).toBeVisible();
    await page.goto("/app/value");
    await expect(page.getByRole("heading", { name: /^About .+ (saved|lost)$/ })).toBeVisible();
    await page.getByLabel("Cost of an hour, US dollars").fill("40");
    await page.getByRole("button", { name: "Save assumptions" }).click();
    await expect(page.getByText(/At \$40\.00 an hour/)).toBeVisible();
  });

  await test.step("export it", async () => {
    await page.goto("/app/documents");
    await page.getByRole("button", { name: "Export" }).click();
    await page.getByLabel("Format").selectOption("csv");
    const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("dialog").getByRole("link", { name: /download/i }).or(page.getByRole("dialog").getByRole("button", { name: /download|export/i })).first().click()]);
    const csv = readFileSync((await download.path())!, "utf8");
    expect(csv).toContain("Delmar Packaging");
    expect(csv).toContain("843.48");
    await page.goto("/app/settings/organization");
    const [all] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "Download everything" }).click()]);
    const zip = readFileSync((await all.path())!);
    expect(zip.subarray(0, 2).toString()).toBe("PK");
    expect(zip.includes("/original-")).toBe(true);
  });

  await test.step("connect an outside system with a read-only key", async () => {
    await page.goto("/app/settings/integrations");
    await page.getByLabel("New key name").fill("Bookkeeping sync");
    await page.getByRole("button", { name: "Create key" }).click();
    const key = (await page.getByTestId("secret").textContent())!;
    await page.getByRole("button", { name: "I have saved it" }).click();
    const headers = { Authorization: `Bearer ${key}` };
    const outside = await (await browser.newContext()).newPage();
    const list = await (await outside.request.get("/api/v1/documents?status=approved", { headers })).json();
    expect(list.items.map((d: { id: string }) => d.id)).toEqual([id]);
    expect((await outside.request.post(`/api/v1/documents/${id}/reopen`, { headers, data: { version: 1 } })).status()).toBe(403);
    await page.getByRole("button", { name: "Revoke" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Revoke" }).click();
    await expect(page.getByText("Bookkeeping sync")).toHaveCount(0);
    expect((await outside.request.get("/api/v1/documents", { headers })).status()).toBe(401);
  });

  await test.step("someone from another company cannot reach the document", async () => {
    const other = await stranger(browser);
    for (const route of ["", "/file", "/pages/1", "/history"]) expect((await call(other, "GET", `/documents/${id}${route}`)).status()).toBe(404);
    expect((await call(other, "DELETE", `/documents/${id}`)).status()).toBe(404);
    expect((await call(other, "GET", `/documents/${id}`, undefined, org)).status()).toBe(403);
    await other.goto(`/app/documents/${id}`);
    await expect(other.getByText(/does not exist or was deleted/)).toBeVisible();
  });

  await test.step("a signed-out visitor is sent to sign in, and back", async () => {
    const out = await (await browser.newContext()).newPage();
    await out.goto(`/app/documents/${id}`);
    await expect(out).toHaveURL(/login\?next=/);
    expect((await out.request.get(`/api/v1/documents/${id}/file?org=${org}`)).status()).toBe(401);
  });

  await test.step("delete it, and nothing remains but the record of the deletion", async () => {
    await page.goto(`/app/documents/${id}`);
    await page.getByRole("button", { name: "Delete document" }).click();
    await page.getByRole("button", { name: "Delete permanently" }).click();
    await expect(page.getByText(/No documents yet/)).toBeVisible();
    for (const route of ["", "/file", "/pages/1"]) expect((await call(page, "GET", `/documents/${id}${route}`)).status()).toBe(404);
    await page.goto("/app/settings/activity");
    await expect(page.getByText("Deleted a document")).toBeVisible();
    await expect(page.getByText("Delmar")).toHaveCount(0);
  });
});

test("a colleague is invited, works within the role, and is removed", async ({ page, browser }) => {
  await signUp(page);
  const email = address("reviewer");
  await page.goto("/app/settings/members");
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Send invitation" }).click();
  await expect(page.getByText(`Invitation sent to ${email}`)).toBeVisible();
  const mate = await (await browser.newContext()).newPage();
  await mate.goto(await linkFor(email, /invit|join/i));
  await mate.getByLabel("Your name").fill("Sam Okafor");
  await mate.getByLabel("Password").fill(PASSWORD);
  await mate.getByRole("button", { name: "Create account and join" }).click();
  await expect(mate.getByRole("heading", { name: "Overview" })).toBeVisible();
  const id = await uploadAndOpen(mate, "clean.pdf");
  await expect(mate.getByRole("button", { name: "Delete document" })).toHaveCount(0);
  expect((await call(mate, "DELETE", `/documents/${id}`)).status()).toBe(403);
  await mate.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(mate.getByText(/by Sam Okafor/).first()).toBeVisible();
  await page.reload();
  await page.getByRole("row", { name: /Sam Okafor/ }).getByRole("button", { name: "Remove" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(page.getByRole("row", { name: /Sam Okafor/ })).toHaveCount(0);
  expect((await call(mate, "GET", `/documents/${id}`)).status()).toBe(403);
});

test("a forgotten password can be replaced, and old sessions end", async ({ page, browser }) => {
  const email = await signUp(page);
  const other = await (await browser.newContext()).newPage();
  await other.goto("/forgot-password");
  await other.getByLabel(/email/i).fill(email);
  await other.getByRole("button", { name: /send|reset/i }).click();
  const link = await linkFor(email, /reset|password/i);
  await other.goto(link);
  await other.getByLabel(/new password/i).fill(`${PASSWORD}-2`);
  await other.getByRole("button", { name: /password/i }).click();
  await expect(other.getByText(/Your password is changed/).first()).toBeVisible();
  await page.goto("/app");
  await expect(page).toHaveURL(/login/);
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("The email or password is incorrect.")).toBeVisible();
  await page.getByLabel("Password").fill(`${PASSWORD}-2`);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
});

test("the plan follows signed payment events", async ({ page }) => {
  test.skip(!process.env.E2E_STRIPE_WEBHOOK_SECRET, "needs the webhook secret of a local installation");
  await signUp(page);
  const org = await page.evaluate(() => localStorage.getItem("stratify.org")!);
  const now = Math.floor(Date.now() / 1000);
  const deliver = async (status: string, price: string, at: number, kind?: string) => {
    const e = stripeEvent(org, status, price, at, kind);
    return page.request.post("/api/v1/billing/webhook", { data: Buffer.from(e.body), headers: { "stripe-signature": e.signature, "content-type": "application/json" } });
  };
  expect((await page.request.post("/api/v1/billing/webhook", { data: "{}", headers: { "stripe-signature": "t=1,v1=00" } })).status()).toBe(400);
  expect((await deliver("active", process.env.E2E_PRICE_STARTER ?? "price_starter_m", now - 20)).status()).toBe(200);
  await page.goto("/app/settings/billing");
  await expect(page.getByText("0 of 200 documents", { exact: true })).toBeVisible();
  await page.goto("/app/settings/integrations");
  await expect(page.getByText("The Starter plan does not include the API or webhooks.")).toBeVisible();
  expect((await call(page, "POST", "/api-keys", { name: "x", can_write: false })).status()).toBe(402);
  await deliver("active", process.env.E2E_PRICE_GROWTH ?? "price_growth_m", now - 10);
  await page.goto("/app/settings/integrations");
  await expect(page.getByRole("button", { name: "Create key" })).toBeEnabled();
  await deliver("unpaid", process.env.E2E_PRICE_GROWTH ?? "price_growth_m", now);
  await page.goto("/app/settings/billing");
  await expect(page.getByText(/limited to the Free plan/)).toBeVisible();
});
