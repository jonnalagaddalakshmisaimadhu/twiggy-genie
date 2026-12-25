import { test, expect, type Page } from "@playwright/test";
const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
async function home(p: Page) {
  p.on("pageerror", (e) => {
    throw e;
  });
  p.on("console", (m) => {
    if (m.type() === "error" && m.text().includes("Content Security Policy"))
      throw Error(m.text());
  });
  await p.goto("/");
  await expect(p.locator(".dish")).toHaveCount(3);
  await p.evaluate(() => document.fonts.ready);
  await expect(p.getByText("Genie online")).toBeVisible();
}
test("layout and responsive navigation", async ({ page: p }) => {
  await home(p);
  for (const [width, height] of [
    [1440, 900],
    [1280, 720],
    [1024, 768],
    [768, 1024],
    [390, 844],
    [360, 740],
    [320, 640],
  ]) {
    await p.setViewportSize({ width, height });
    await p.waitForTimeout(180);
    if (![768, 320].includes(width))
      await p.screenshot({ path: "test-results/home" + width + ".png" });
    expect(
      await p.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    if (width === 1024 || width === 768) {
      expect(
        await p
          .locator(".new")
          .evaluate((el) => el.getBoundingClientRect().height),
      ).toBeLessThanOrEqual(56);
    }
    if (width === 320) {
      expect(
        await p
          .locator(".prompts")
          .evaluate((el) => el.scrollWidth - el.clientWidth),
      ).toBeLessThanOrEqual(1);
    }
  }
  await button(p, "Open navigation").click();
  await p.keyboard.press("Escape");
  await button(p, "Open cart").click();
  await expect(p.getByRole("dialog")).toContainText("Your cart is empty");
  await button(p, "Close").click();
});
const modal = (p: Page) => p.getByRole("dialog");
const click = (p: Page, name: string) => button(p, name).click();
const close = (p: Page) => click(p, "Close");
const say = async (p: Page, text: string) => {
  await p.getByRole("textbox", { name: "Message Genie" }).fill(text);
  await p.keyboard.press("Enter");
  await expect(p.locator(".userbubble").last()).toHaveText(text);
  await expect(button(p, "Stop response")).toHaveCount(0, { timeout: 130000 });
};
test("desktop browse, favorites and edit controls", async ({ page: p }) => {
  await home(p);
  await click(p, "Toggle sidebar");
  await expect(p.locator(".sidebar")).toBeHidden();
  await click(p, "Toggle sidebar");
  const first = p.locator(".dish").first();
  const original = await first.locator("strong").innerText();
  await click(p, "Shuffle");
  await expect(first.locator("strong")).not.toHaveText(original);
  await first.locator(".heart").click();
  await click(p, "Saved dishes");
  await expect(modal(p).locator(".row")).toHaveCount(1);
  await modal(p).locator(".foodrow").first().click();
  await expect(modal(p)).toContainText("Declared allergens");
  await click(p, "Back");
  await close(p);
  await first.locator(".heart").click();
  await click(p, "Saved dishes");
  await expect(modal(p)).toContainText("No saved matches");
  await close(p);
  await click(p, "Browse restaurants");
  await expect(
    modal(p).getByRole("textbox", {
      name: "Search restaurants, cuisines or dishes",
    }),
  ).toBeVisible();
  await modal(p).locator("input").fill("Chaat Hub 1");
  await modal(p).locator(".row").first().click();
  await click(p, "All restaurants");
  await modal(p).locator("input").fill("Chaat Hub 1");
  await modal(p).locator(".row").first().click();
  await modal(p).locator("input").fill("Mysore");
  await modal(p).locator(".foodrow").first().click();
  await modal(p).locator(".detail .link").click();
  await modal(p).locator(".foodrow").first().click();
  await modal(p).locator(".primary").click();
  await expect(p.locator(".line")).toContainText("Mysore Masala Dosa");
  await click(p, "Increase quantity");
  await expect(p.locator(".total")).toContainText("₹686");
  await click(p, "Decrease quantity");
  await expect(p.locator(".total")).toContainText("₹343");
  await click(p, "Replace item");
  await modal(p).locator("input").fill("Idli");
  await modal(p).locator(".plus").first().click();
  await expect(p.locator(".line")).toContainText("Idli");
  await click(p, "Remove item");
  await expect(p.locator(".right")).toContainText("Your cart is empty");
  await click(p, "Explore restaurants");
  await modal(p).locator("input").fill("missing123");
  await expect(modal(p)).toContainText("No matches");
  await close(p);
  await click(p, "My orders");
  await modal(p).getByText("Browse restaurants").click();
  await expect(modal(p)).toHaveAccessibleName("Restaurants");
});
test("stream, approvals, restored chat and cancellation", async ({
  page: p,
}) => {
  await home(p);
  await say(p, "Make it two.");
  await expect(p.locator(".answer").last()).toContainText("Which dish");
  await say(p, "Add D0001");
  await expect(p.locator(".line")).toContainText("₹686");
  await p.locator("summary").last().click();
  await expect(p.locator(".trace").last()).toContainText("quantity = 2");
  await expect(p.locator(".trace").last()).toContainText("add_to_cart");
  await p.screenshot({ path: "test-results/trace.png" });
  await click(p, "Review order");
  await click(p, "Decline");
  await expect(p.locator(".answer").last()).toContainText("stopped checkout");
  await p.getByRole("textbox").fill("Order this");
  await click(p, "Send message");
  await expect(button(p, "Decline")).toBeVisible();
  await click(p, "View approval");
  await p.screenshot({ path: "test-results/approval.png" });
  await p.getByRole("button", { name: /Place order/ }).click();
  await expect(p.locator(".orderrow").last()).toContainText("Placed");
  await click(p, "Track order");
  await expect(modal(p)).toContainText("Mysore");
  await click(p, "Cancel order");
  await click(p, "Keep order");
  await click(p, "Cancel order");
  await click(p, "Yes, cancel");
  await expect(modal(p)).toContainText("Cancelled");
  await close(p);
  await expect(p.locator(".answer").last()).toContainText("Cancelled");
  await p.locator(".new").click();
  await expect(p.locator("h1")).toBeVisible();
  await p.locator(".recent button").first().click();
  await expect(p.locator(".answer").last()).toContainText("Cancelled");
  await p.reload();
  await expect(p.locator(".answer").last()).toContainText("Cancelled");
  await p.locator(".orderrow").last().click();
  await close(p);
  await click(p, "My orders");
  await modal(p).locator(".orderrow").first().click();
  await expect(modal(p)).toContainText("Cancelled");
  await close(p);
  await p.keyboard.press("Control+k");
  await expect(p.locator("h1")).toBeVisible();
});
test("signup, preferences, delivery location, settings, logout and login", async ({
  page: p,
}) => {
  await home(p);
  await click(p, "Bengaluru");
  await click(p, "Delhi");
  await expect(button(p, "Delhi")).toBeVisible();
  await click(p, "Food preferences");
  await modal(p).getByLabel("Diet").selectOption("veg");
  await modal(p).getByText("Peanut", { exact: true }).click();
  await modal(p).getByLabel("Budget").fill("600");
  await click(p, "Save profile");
  await click(p, "Settings");
  await modal(p).locator("input").check();
  await modal(p).getByText("Profile & food preferences").click();
  await expect(modal(p).getByLabel("Diet")).toHaveValue("veg");
  await expect(modal(p).getByLabel("Peanut")).toBeChecked();
  await close(p);
  await p.locator(".identity").click();
  await modal(p)
    .getByText(/New to Twiggy/)
    .click();
  const email = "web" + Date.now() + "@example.com";
  const password = crypto.randomUUID();
  await modal(p).getByLabel("Name", { exact: true }).fill("Test User");
  await modal(p).getByLabel("Email").fill(email);
  await modal(p).getByLabel("Password").fill(password);
  await modal(p).getByLabel("Delivery address").fill("Test street");
  await modal(p).locator(".primary").click();
  await expect(p.locator(".identity")).toContainText("Test User");
  await p.locator(".identity").click();
  await expect(modal(p)).toContainText(email);
  await close(p);
  await click(p, "Settings");
  await click(p, "Log out");
  await expect(p.locator(".identity")).toContainText("Guest");
  await click(p, "Settings");
  await click(p, "Create account");
  await modal(p)
    .getByText(/Already have/)
    .click();
  await modal(p).getByLabel("Email").fill(email);
  await modal(p).getByLabel("Password").fill("wrong-test-password");
  await click(p, "Log in");
  await expect(p.getByRole("alert")).toContainText("Invalid");
  await click(p, "Dismiss error");
  await modal(p).getByLabel("Password").fill(password);
  await click(p, "Log in");
  await expect(p.locator(".identity")).toContainText("Test User");
});
test("mobile cart and high-value approvals with pushed order timeline", async ({
  page: p,
}) => {
  await p.setViewportSize({ width: 390, height: 844 });
  await home(p);
  await p.locator(".dish .plus").first().click();
  await expect(modal(p)).toHaveAccessibleName("Your cart");
  await modal(p).getByLabel("Remove item").click();
  await close(p);
  await say(p, "Add 6 D0001");
  await click(p, "Open cart");
  await expect(modal(p)).toContainText("₹2,058");
  await click(p, "Review order");
  await p.getByRole("button", { name: /Approve total/ }).click();
  await expect(p.locator(".quote").last()).toContainText("second time");
  await p.getByRole("button", { name: /Confirm high value ·/ }).click();
  await expect(p.locator(".orderrow")).toContainText("Placed");
  await p.locator(".orderrow").click();
  await expect(modal(p)).toContainText("Accepted ·", { timeout: 11000 });
  await p.screenshot({ path: "test-results/tracking.png" });
  await expect(modal(p)).toContainText("Preparing ·", { timeout: 10000 });
  await expect(button(p, "Cancel order")).toHaveCount(0);
  await close(p);
  await expect(p.locator(".orderrow")).toContainText("Delivered", {
    timeout: 18000,
  });
  await click(p, "Open navigation");
  await click(p, "My orders");
  await expect(modal(p)).toContainText("Delivered");
});
test("real quick prompts, trace, chat dish, errors and stopping", async ({
  page: p,
}) => {
  test.setTimeout(380000);
  await home(p);
  for (const prompt of ["Something spicy", "Veg under ₹300", "Under 30 min"]) {
    await click(p, prompt);
    await expect(p.locator(".userbubble")).toBeVisible();
    await expect(button(p, "Stop response")).toHaveCount(0, {
      timeout: 128000,
    });
    await expect(p.locator(".answer .dish").first()).toBeVisible();
    await expect(p.locator(".trace")).toContainText("search_restaurants");
    await p.locator(".trace summary").click();
    await expect(p.locator(".call").last()).toContainText("restaurants");
    if (prompt === "Something spicy") {
      await p.locator(".answer .heart").first().click();
      await p.locator(".answer .dishface").first().click();
      await expect(modal(p)).toContainText("Declared allergens");
      await close(p);
      await p.locator(".answer .plus").first().click();
      await expect(p.locator(".line")).toHaveCount(1);
      await click(p, "Remove item");
      await expect(p.locator(".line")).toHaveCount(0);
    }
    await p.locator(".new").click();
  }
  await say(p, "Add D0001");
  await say(p, "Make it 100");
  await say(p, "Add D0001");
  await expect(p.locator(".answer").last().locator(".warning")).toBeVisible();
  await expect(p.locator(".trace").last()).toContainText("INVALID_QUANTITY");
  await p.locator(".new").click();
  await click(p, "Something spicy");
  await click(p, "Stop response");
  await expect(p.locator(".answer .warning")).toContainText("stopped");
});
test("two isolated browsers, reconnect, stale preview and order history paging", async ({
  page: p,
  browser,
}) => {
  await home(p);
  const other = await browser.newPage();
  await home(other);
  const post = async (path: string, body: object) =>
    p.evaluate(
      async ([path, body, origin]) => {
        const result = await fetch(origin + "/api/" + path, {
          method: "POST",
          headers: {
            Authorization: "Bearer " + sessionStorage.getItem("twiggy.session"),
            "Content-Type": "application/json",
          },
          body: JSON.stringify(body),
        });
        if (!result.ok) throw Error("Test setup failed " + result.status);
        return result.json();
      },
      [path, body, process.env.GENIE_API!] as const,
    );
  await post("cart/items", { dish_id: "D0001" });
  await expect(p.locator(".line")).toHaveCount(1);
  await expect(other.locator(".line")).toHaveCount(0);
  await click(p, "Review order");
  await expect(button(p, "Decline")).toBeVisible();
  await post("cart/items", { dish_id: "D0001" });
  await expect(button(p, "Decline")).toHaveCount(0);
  await p.reload();
  await expect(p.locator(".total").last()).toContainText("686");
  for (let n = 0; n < 21; n++) {
    if (n) await post("cart/items", { dish_id: "D0001" });
    const { confirmation_id } = await post("orders/preview", {});
    await post("orders/approve", { confirmation_id });
    await post("orders", { confirmation_id });
  }
  await click(p, "My orders");
  await click(p, "Older orders");
  await expect(modal(p).locator(".orderrow")).toHaveCount(21);
  await click(other, "My orders");
  await expect(modal(other)).toContainText("No orders yet");
  await other.close();
});
test("chat history paging", async ({ page: p }) => {
  await home(p);
  await say(p, "Show my cart");
  await p.evaluate(async (origin) => {
    const headers = {
      Authorization: "Bearer " + sessionStorage.getItem("twiggy.session"),
      "Content-Type": "application/json",
    };
    for (let i = 0; i < 25; i++) {
      const r = await fetch(origin + "/api/chat", {
        method: "POST",
        headers,
        body: JSON.stringify({
          thread_id: sessionStorage.getItem("thread"),
          message: "Show my cart",
        }),
      });
      if (!r.ok) throw Error(String(r.status));
    }
  }, process.env.GENIE_API!);
  await p.reload();
  await click(p, "Load earlier messages");
  await expect(p.locator(".userbubble")).toHaveCount(26);
});
