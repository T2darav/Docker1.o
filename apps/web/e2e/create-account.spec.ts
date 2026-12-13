import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { PASSWORD as password, uniqueEmail } from "./helpers";

test("create account, sign out, sign back in", async ({ page }) => {
  const email = uniqueEmail();

  await page.goto("/");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Display name").fill("E2E User");
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();

  await expect(page.getByRole("heading", { name: "Welcome, E2E User!" })).toBeVisible();
  await expect(page.getByText(`Signed in as ${email}`)).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);

  await page.getByLabel("Email").fill(email.toUpperCase());
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "E2E User" })).toBeVisible();

  // Same email again is rejected by the API and the message reaches the user.
  await page.goto("/");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Display name").fill("Someone Else");
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(
    "An account with this email already exists.",
  );
});

test("client-side validation matches the API rules", async ({ page, request }) => {
  await page.goto("/");
  await page.getByLabel("Email").fill("someone@example.com");
  await page.getByLabel("Display name").fill("Someone");
  await page.getByLabel("Password").fill("11-chars!!!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Use at least 12 characters.")).toBeVisible();

  // The API must reject what the form rejects (catches the two drifting apart).
  const response = await request.post("/api/v1/accounts", {
    data: { email: "someone@example.com", display_name: "Someone", password: "11-chars!!!" },
  });
  expect(response.status()).toBe(422);
});

test("public pages have no detectable accessibility violations", async ({ page }) => {
  for (const path of ["/", "/login", "/pricing"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
    expect(results.violations, path).toEqual([]);
  }
});
