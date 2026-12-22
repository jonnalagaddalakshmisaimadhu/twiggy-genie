import { defineConfig } from "@playwright/test";
if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(process.env.GENIE_API || ""))
  throw Error(
    "Use the isolated PostgreSQL fixture via python -m pytest tests/browser_genie.py",
  );
if (
  process.env.GENIE_WEB &&
  !/^http:\/\/127\.0\.0\.1:\d+$/.test(process.env.GENIE_WEB)
)
  throw Error("Only loopback UI allowed in tests");
export default defineConfig({
  testDir: "./tests",
  grep: process.env.PW_GREP ? new RegExp(process.env.PW_GREP) : undefined,
  workers: 1,
  timeout: 150000,
  expect: { timeout: 12000 },
  use: {
    baseURL: process.env.GENIE_WEB || process.env.GENIE_API,
    channel: "chrome",
    headless: true,
    screenshot: "only-on-failure",
    actionTimeout: 9000,
    viewport: { width: 1440, height: 900 },
  },
});
