import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { signUp } from "./helpers";

// Tests tagged @local assume the compose stack (AGENT_BACKEND=stub, no payment keys);
// staging acceptance skips them (deploy.yml: --grep-invert @local).
const BRIEF = "Handmade ceramic mugs for coffee lovers. Prices $20-40, sold online.";

test("agent builds a store plan", async ({ page }) => {
  await signUp(page);
  await page.getByLabel("What do you want to sell?").fill(BRIEF);
  await page.getByRole("button", { name: "Build my store plan" }).click();

  const run = page.locator(".run").first();
  // The worker finishes and the page's polling picks it up (a real model run takes longer).
  await expect(run.getByText("Ready")).toBeVisible({ timeout: 180_000 });
  await run.getByText("View plan").click();
  await expect(run.getByRole("heading", { name: "Launch checklist" })).toBeVisible();

  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations).toEqual([]);
});

test("the free quota explains itself and points to Pro", { tag: "@local" }, async ({ page }) => {
  await signUp(page);
  // AGENT_RUNS_PER_DAY_FREE is 3: the 4th request of the day is refused.
  for (let i = 0; i < 4; i++) {
    await page.getByLabel("What do you want to sell?").fill(`${BRIEF} Variant ${i}.`);
    await page.getByRole("button", { name: "Build my store plan" }).click();
    await expect(page.getByRole("button", { name: "Build my store plan" })).toBeEnabled();
  }
  const alert = page.getByRole("main").getByRole("alert").first();
  await expect(alert).toContainText("Your plan allows 3 build-outs per day.");
  await alert.getByRole("link", { name: "See Pro plans" }).click();
  await expect(page).toHaveURL(/\/pricing$/);
});

test("pricing recommends monthly with the real saving", async ({ page }) => {
  await page.goto("/pricing");
  const monthly = page.getByRole("region", { name: "Pro monthly" });
  await expect(monthly.getByText(/^Best value · save \d+%$/)).toBeVisible();
  await expect(monthly.getByText("/ month")).toBeVisible();
  await expect(page.getByRole("region", { name: "Pro 30-day pass" }).getByText("once")).toBeVisible();
  await expect(monthly.getByRole("link", { name: "Create a free account to upgrade" })).toBeVisible();
});

test("without payment keys, pricing says so instead of failing", { tag: "@local" }, async ({ page }) => {
  await signUp(page);
  await page.goto("/pricing");
  await expect(
    page.getByRole("region", { name: "Pro monthly" }).getByText("Payments aren't set up in this environment yet."),
  ).toBeVisible();
});
