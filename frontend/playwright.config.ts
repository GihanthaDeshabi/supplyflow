import { defineConfig, devices } from "@playwright/test";

/** Runs against a SupplyFlow that is already running, with demo data loaded.
 *  Locally on Windows it drives the installed Edge, so no browser has to be downloaded. */
export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 30_000,
  workers: 2,
  retries: process.env.CI ? 1 : 0,
  forbidOnly: Boolean(process.env.CI),
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    ...devices["Desktop Chrome"],
    channel: !process.env.CI && process.platform === "win32" ? "msedge" : undefined,
    baseURL: process.env.BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
  },
});
