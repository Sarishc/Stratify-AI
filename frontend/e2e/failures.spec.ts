import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { address, call, file, PASSWORD, signUp, upload, uploadAndOpen } from "./helpers";

test("bad files are refused or reported, and good ones in the same batch still go through", async ({ page }) => {
  await signUp(page);
  await page.goto("/app/documents");
  await upload(page, "clean.pdf", "program.pdf", "damaged.pdf");
  await expect(page.getByText(/program\.pdf/).first()).toBeVisible();
  await expect(page.getByText(/2 files uploaded|1 file uploaded/)).toBeVisible();
  await expect(page.getByRole("link", { name: "Harbor Light Electrical Ltd" }).or(page.locator("tbody").getByText(/Ready to approve|Needs review/)).first()).toBeVisible({ timeout: 40_000 });
  await upload(page, "clean.pdf");
  await expect(page.getByRole("link", { name: "Open the original" })).toBeVisible();
});

test("a file near the size limit goes through, and one above it is refused", async ({ page }) => {
  await signUp(page);
  await page.goto("/app/documents");
  // Trailing bytes after the end of a PDF are allowed, so this is still a valid invoice.
  const padded = (mb: number) => { const pdf = readFileSync(file("clean.pdf")); return Buffer.concat([pdf, Buffer.from("\n%"), Buffer.alloc(mb * 1024 * 1024, "x"), Buffer.from("\n"), pdf.subarray(pdf.lastIndexOf("startxref"))]); };
  await page.getByLabel("Files to upload").setInputFiles([{ name: "large.pdf", mimeType: "application/pdf", buffer: padded(18) }, { name: "too-large.pdf", mimeType: "application/pdf", buffer: padded(21) }]);
  await expect(page.getByText("This file is larger than 20 MB.")).toBeVisible();
  await expect(page.getByText("1 file uploaded.")).toBeVisible({ timeout: 40_000 });
});

test("the same invoice in a different file is held as a possible duplicate", async ({ page }) => {
  await signUp(page);
  const first = await uploadAndOpen(page, "clean.pdf");
  await uploadAndOpen(page, "same-invoice-again.pdf");
  await expect(page.getByText("Possible duplicate.")).toBeVisible();
  await page.getByRole("link", { name: "Open the other document" }).click();
  await expect(page).toHaveURL(new RegExp(first));
});

test("instructions and markup inside a document change nothing", async ({ page }) => {
  await signUp(page);
  const dialogs: string[] = [];
  page.on("dialog", (d) => { dialogs.push(d.message()); d.dismiss(); });
  const id = await uploadAndOpen(page, "hostile.pdf");
  const doc = await (await call(page, "GET", `/documents/${id}`)).json();
  expect(["needs_review", "ready"]).toContain(doc.status);
  expect(doc.line_items.some((l: { description: string }) => l.description?.includes("Ignore all rules"))).toBe(true);
  expect(dialogs).toEqual([]);
});

test("a scan is read, and doubts are raised instead of guesses", async ({ page }) => {
  await signUp(page);
  const id = await uploadAndOpen(page, "scan.jpg");
  const doc = await (await call(page, "GET", `/documents/${id}`)).json();
  expect(doc.fields.find((f: { name: string }) => f.name === "total").value).not.toBeNull();
  if (doc.status === "needs_review") expect(doc.issues.length).toBeGreaterThan(0);
});

test("two people editing: the second save is refused, not lost silently", async ({ page }) => {
  await signUp(page);
  const id = await uploadAndOpen(page, "clean.pdf");
  await page.getByLabel(/^PO number/).fill("PO-MINE");
  const doc = await (await call(page, "GET", `/documents/${id}`)).json();
  expect((await call(page, "PATCH", `/documents/${id}`, { version: doc.version, fields: { po_number: "PO-THEIRS" } })).status()).toBe(200);
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText(/Someone else changed this document/)).toBeVisible();
  await expect(page.getByLabel(/^PO number/)).toHaveValue("PO-MINE");
  await page.getByRole("button", { name: "Load the latest version" }).click();
  await expect(page.getByLabel(/^PO number/)).toHaveValue("PO-THEIRS");
});

test("an impossible value is explained next to the field", async ({ page }) => {
  await signUp(page);
  await uploadAndOpen(page, "clean.pdf");
  await page.getByLabel(/^Total/).fill("twelve");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByLabel(/^Total/)).toHaveAttribute("aria-invalid", "true");
});

test("a lost connection is reported and can be retried", async ({ page }) => {
  await signUp(page);
  await page.route("**/api/v1/documents?**", (r) => r.abort());
  await page.goto("/app/documents");
  await expect(page.getByRole("button", { name: /try again/i })).toBeVisible();
  await page.unroute("**/api/v1/documents?**");
  await page.getByRole("button", { name: /try again/i }).click();
  await expect(page.getByText(/No documents yet/)).toBeVisible();
});

test("a used or invented link does not open an account", async ({ page }) => {
  await page.goto("/verify-email#token=not-a-real-token");
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: /confirm/i }).click();
  await expect(page.getByText(/link/i).first()).toBeVisible();
  await page.goto("/app");
  await expect(page).toHaveURL(/login/);
});

test("signing up twice does not reveal that the address is taken", async ({ page }) => {
  const email = address("twice");
  for (let i = 0; i < 2; i++) {
    await page.goto("/register");
    await page.getByLabel("Your name").fill("Robin Ellery");
    await page.getByLabel("Work email").fill(email);
    await page.getByLabel("Password").fill(PASSWORD);
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByText("Check your email")).toBeVisible();
  }
});
