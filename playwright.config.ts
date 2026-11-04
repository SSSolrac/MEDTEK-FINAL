import { defineConfig } from "@playwright/test";
export default defineConfig({
  workers: 1,
  timeout: 60000,
  expect: { timeout: 10000 },
  testDir: "./tests",
  testIgnore: "preview.spec.ts",
  use: {
    baseURL: "http://127.0.0.1:5174",
    viewport: { width: 1440, height: 1000 },
    channel: "chrome",
  },
  webServer: {
    command: "npm run dev -- --host 127.0.0.1 --port 5174 --strictPort",
    url: "http://127.0.0.1:5174",
    reuseExistingServer: false,
    env: { VITE_AUTH_MODE: "api", VITE_BACKEND_MODE: "legacy" },
  },
  reporter: "list",
});
