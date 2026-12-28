import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { signUp, uploadAndOpen } from "./helpers";

const PUBLIC = ["/", "/product", "/pricing", "/security", "/contact", "/help", "/help/api", "/privacy", "/terms", "/login", "/register", "/forgot-password"];
const APP = ["/app", "/app/documents", "/app/vendors", "/app/ask", "/app/value", ...["organization", "members", "fields", "integrations", "billing", "activity", "account"].map((s) => `/app/settings/${s}`)];

async function check(page: Page, path: string) {
  const errors: string[] = [];
  const onConsole = (m: { type(): string; text(): string }) => { if (m.type() === "error") errors.push(m.text()); };
  const onError = (e: Error) => errors.push(e.message);
  page.on("console", onConsole); page.on("pageerror", onError);
  await page.goto(path);
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("heading", { level: 1 }), `${path} has one main heading`).toHaveCount(1);
  const audit = async (at: string) => {
    const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
    expect.soft(axe.violations.map((v) => `${path} ${at}: ${v.id} ${v.nodes.map((n) => n.target).join(" ")}`)).toEqual([]);
  };
  await audit("wide");
  await page.setViewportSize({ width: 375, height: 812 });
  await audit("phone");
  expect.soft(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${path} fits a phone`).toBeLessThanOrEqual(0);
  await page.setViewportSize({ width: 1280, height: 720 });
  expect.soft(errors, `${path} console`).toEqual([]);
  page.off("console", onConsole); page.off("pageerror", onError);
  return page.locator("a[href^='/']").evaluateAll((a) => a.map((x) => x.getAttribute("href")!.split("#")[0]!));
}

async function alive(page: Page, links: Set<string>) {
  for (const l of links) expect.soft((await page.request.get(l)).status(), l).toBeLessThan(400);
}

test("public pages are accessible, fit a phone, and have no dead links", async ({ page }) => {
  const links = new Set<string>();
  for (const p of PUBLIC) (await check(page, p)).forEach((l) => links.add(l));
  await alive(page, links);
});

test("application pages are accessible, fit a phone, and have no dead links", async ({ page }) => {
  await signUp(page);
  const id = await uploadAndOpen(page, "misprinted.pdf");
  const links = new Set<string>();
  for (const p of [...APP, `/app/documents/${id}`]) (await check(page, p)).forEach((l) => links.add(l));
  await alive(page, links);
});

test("a document can be corrected and approved with the keyboard alone", async ({ page }) => {
  await signUp(page);
  await uploadAndOpen(page, "misprinted.pdf");
  await page.getByLabel(/^Total/).focus();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("843.48");
  await page.keyboard.press("ControlOrMeta+s");
  await expect(page.getByText("Ready to approve")).toBeVisible();
  await page.getByRole("button", { name: "Approve", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Approved", { exact: true })).toBeVisible();
});
