import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  reporter: "list",
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:5174",
    channel: process.env.PLAYWRIGHT_BUNDLED_CHROMIUM ? undefined : "chrome",
    headless: true,
  },
  webServer: process.env.PLAYWRIGHT_START_SERVER ? {
    command: "npm run dev -- --port 5174 --strictPort",
    url: "http://127.0.0.1:5174",
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  } : undefined,
});
