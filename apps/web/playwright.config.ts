import { defineConfig } from "@playwright/test";

/** Expects the API on port 8000 and an empty or demo database. Never point this at real data. */
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 60_000,
  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
    launchOptions: { executablePath: process.env.CHROMIUM_PATH || undefined },
  },
  webServer: { command: "npm start", url: "http://localhost:3000", reuseExistingServer: true },
});
