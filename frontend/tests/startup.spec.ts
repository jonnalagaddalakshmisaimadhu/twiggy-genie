import { test, expect } from "@playwright/test";

test("cold startup retries reads and creates only one guest", async ({
  page,
}) => {
  let checks = 0,
    profiles = 0,
    writes = 0;
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/api/eval/token")) writes++;
  });
  await page.route("**/ready", (r) => {
    if (++checks === 1) return r.abort("timedout");
    return r.continue();
  });
  await page.route("**/api/profile", (r) => {
    if (++profiles === 1) return r.abort("failed");
    return r.continue();
  });
  await page.goto("/");
  await expect(page.getByText(/Reconnecting to Twiggy/)).toBeVisible();
  await expect(page.locator(".dish")).toHaveCount(3);
  expect([checks, profiles, writes]).toEqual([2, 2, 1]);
});

test("bounded retries preserve the session on manual retry", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.locator(".dish")).toHaveCount(3);
  let attempts = 0,
    writes = 0;
  page.on("request", (r) => {
    if (r.method() === "POST") writes++;
  });
  await page.route("**/ready", (r) => {
    attempts++;
    return r.fulfill({
      status: 503,
      headers: { "Access-Control-Allow-Origin": "*" },
    });
  });
  await page.reload();
  const retry = page.getByRole("button", { name: "Try again" });
  await expect(retry).toBeVisible();
  expect(attempts).toBe(3);
  await page.unroute("**/ready");
  await retry.click();
  await expect(page.locator(".dish")).toHaveCount(3);
  expect(writes).toBe(0);
});

test("an uncertain token write is not automatically replayed", async ({
  page,
}) => {
  let attempts = 0;
  await page.route("**/api/eval/token", (r) => {
    attempts++;
    return r.abort("timedout");
  });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  expect(attempts).toBe(1);
});
