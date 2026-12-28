import { createHmac, randomBytes } from "node:crypto";
import path from "node:path";
import { expect, type Browser, type Page } from "@playwright/test";

export const MAIL = process.env.MAIL_URL ?? "http://localhost:8025";
export const PASSWORD = `e2e-${randomBytes(9).toString("hex")}`;
export const file = (name: string) => path.join(__dirname, "files", name);
export const address = (who: string) => `${who}-${randomBytes(5).toString("hex")}@e2e.example`;

/** Waits for a real email and returns the link in it. */
export async function linkFor(email: string, subject: RegExp): Promise<string> {
  let link = "";
  await expect.poll(async () => {
    const found = await (await fetch(`${MAIL}/api/v1/search?query=${encodeURIComponent(`to:"${email}"`)}`)).json();
    const hit = found.messages?.find((m: { Subject: string }) => subject.test(m.Subject));
    if (!hit) return "";
    const text = (await (await fetch(`${MAIL}/api/v1/message/${hit.ID}`)).json()).Text as string;
    return (link = text.match(/https?:\/\/\S+#token=\S+/)?.[0] ?? "");
  }, { timeout: 20_000 }).not.toBe("");
  return link;
}

export async function signUp(page: Page, name = "Robin Ellery", org = "Copperline Books") {
  const email = address("owner");
  await page.goto("/register");
  await page.getByLabel("Your name").fill(name);
  await page.getByLabel("Work email").or(page.getByLabel("Email")).first().fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: /create account/i }).click();
  await expect(page.getByText(/check your email/i).first()).toBeVisible();
  await page.goto(await linkFor(email, /confirm/i));
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: /confirm/i }).click();
  await page.getByLabel("Organization name").fill(org);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  return email;
}

export async function upload(page: Page, ...names: string[]) {
  await page.getByLabel("Files to upload").setInputFiles(names.map(file));
}

/** Uploads one file and opens it once the background worker has read it. */
export async function uploadAndOpen(page: Page, name: string) {
  await page.goto("/app/documents");
  await upload(page, name);
  await page.getByRole("link", { name: "Open it" }).click();
  await page.waitForURL(/\/documents\/[0-9a-f-]{36}$/);
  await expect(page.getByText(/^(Needs review|Ready to approve|Could not be read)$/).first()).toBeVisible({ timeout: 40_000 });
  return page.url().split("/").at(-1)!;
}

/** Calls the API as the signed-in browser user. */
export async function call(page: Page, method: string, route: string, data?: unknown, org?: string) {
  const id = org ?? (await page.evaluate(() => localStorage.getItem("stratify.org")))!;
  return page.request.fetch(`/api/v1${route}`, { method, data, headers: { "X-Requested-With": "stratify", "X-Org-Id": id } });
}

export async function stranger(browser: Browser) {
  const page = await (await browser.newContext()).newPage();
  await signUp(page, "Alex Stone", "Unrelated Ltd");
  return page;
}

/** A signed event like the ones Stripe sends. Only possible with the secret of a local installation. */
export function stripeEvent(orgId: string, status: string, price: string, at = Math.floor(Date.now() / 1000), kind = "updated") {
  const secret = process.env.E2E_STRIPE_WEBHOOK_SECRET!;
  const id = orgId.slice(0, 8);
  const body = JSON.stringify({ id: `evt_${randomBytes(8).toString("hex")}`, object: "event", type: `customer.subscription.${kind}`, created: at, livemode: false,
    data: { object: { id: `sub_${id}`, customer: `cus_${id}`, status, metadata: { org_id: orgId }, cancel_at_period_end: false, items: { data: [{ price: { id: price }, current_period_end: at + 2_592_000 }] } } } });
  return { body, signature: `t=${at},v1=${createHmac("sha256", secret).update(`${at}.${body}`).digest("hex")}` };
}

/** What an authenticator app shows (RFC 6238). */
export function totp(secret: string, at = Date.now()) {
  const bits = [...secret].map((c) => "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".indexOf(c).toString(2).padStart(5, "0")).join("");
  const key = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
  const step = Buffer.alloc(8);
  step.writeBigUInt64BE(BigInt(Math.floor(at / 30_000)));
  const mac = createHmac("sha1", key).update(step).digest();
  return ((mac.readUInt32BE(mac[19]! & 15) & 0x7fffffff) % 1_000_000).toString().padStart(6, "0");
}
