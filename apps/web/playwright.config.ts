import { defineConfig, devices } from "@playwright/test";

// Runs against a live stack: `make up` locally, docker compose in CI,
// or a deployed environment (E2E_BASE_URL=https://staging.example.com).
export default defineConfig({
  testDir: "e2e",
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
