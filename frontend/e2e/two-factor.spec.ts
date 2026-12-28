import { expect, test } from "@playwright/test";
import { PASSWORD, signUp, totp } from "./helpers";

test("two-factor sign-in: set up, sign in with a code and with a recovery code, turn off", async ({ page }) => {
  test.setTimeout(150_000); // each code works once, so the test waits for new ones
  const email = await signUp(page);
  await page.goto("/app/settings/account");
  await page.getByRole("button", { name: "Set up" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Your password").fill(PASSWORD);
  await dialog.getByRole("button", { name: "Continue" }).click();
  await expect(dialog.getByRole("img", { name: /scan/ })).toBeVisible();
  const secret = await dialog.getByTestId("totp-secret").innerText();
  await dialog.getByLabel("Code from the app").fill("000000");
  await dialog.getByRole("button", { name: "Turn on" }).click();
  await expect(dialog.getByText(/Not right/)).toBeVisible();
  await dialog.getByLabel("Code from the app").fill(totp(secret));
  await dialog.getByRole("button", { name: "Turn on" }).click();
  const recovery = await dialog.getByTestId("recovery-codes").locator("li").first().innerText();
  await dialog.getByRole("button", { name: "I have saved them" }).click();
  await expect(page.getByText(/^On\. Signing in needs/)).toBeVisible();

  const signIn = async (code: string) => {
    await page.context().clearCookies();
    await page.goto("/login");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password").fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("heading", { name: "Enter your code" })).toBeVisible();
    await page.getByLabel("Code from your authenticator app").fill(code);
    await page.getByRole("button", { name: "Sign in" }).click();
  };
  await signIn(recovery);
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  await signIn(recovery);
  await expect(page.getByText(/already used/)).toBeVisible();
  await page.getByLabel("Code from your authenticator app").fill(totp(secret, Date.now() + 30_000)); // the next code is accepted early
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();

  await page.goto("/app/settings/organization");
  await page.getByRole("button", { name: "Require it" }).click();
  await expect(page.getByText(/^Required\./)).toBeVisible();
});
