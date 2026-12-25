import { test, expect, type Page } from "@playwright/test";

const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
async function home(p: Page) {
  await p.goto("/");
  await expect(p.getByText("Genie online")).toBeVisible();
  await expect(p.locator(".dish")).toHaveCount(3);
}

test("shared group draft with two independent sessions and explicit host approval", async ({
  page: p,
  browser,
}) => {
  await home(p);
  await p.context().grantPermissions(["clipboard-write", "clipboard-read"]);
  await button(p, "Group order").click();
  await p.getByLabel("Group restaurant").selectOption("R001");
  await button(p, "Create group").click();
  const link = await p.getByLabel("Invitation link").inputValue();
  await button(p, "Copy link").click();
  await expect(button(p, "Copied")).toBeVisible();
  const g = await browser.newPage({ viewport: { width: 390, height: 844 } });
  try {
    await g.goto(link);
    await button(g, "Join group").click();
    await expect(g).not.toHaveURL(/join=/);
    await g.getByLabel("Search group dishes").fill("Mysore");
    await button(g, "Add D0001").click();
    await expect(g.getByRole("dialog")).toContainText("Guest 1 · 1 ×");
    await button(g, "Remove D0001").click();
    await expect(g.getByRole("dialog")).not.toContainText("Guest 1 · 1 ×");
    await button(g, "Add D0001").click();
    await expect(g.getByRole("dialog")).toContainText("Guest 1 · 1 ×");
    await expect(button(g, "Close group & review cart")).toHaveCount(0);
    await button(p, "Refresh group").click();
    await expect(p.getByRole("dialog")).toContainText("Guest 1 · 1 ×");
    await button(p, "Add D0005").click();
    await expect(p.getByRole("dialog")).toContainText("Host · 1 ×");
    await button(p, "Close group & review cart").click();
    await expect(p.getByRole("dialog")).toHaveAccessibleName("Your cart");
    await expect(p.getByRole("dialog")).toContainText("₹629");
    await p.getByRole("dialog").getByText("Review order").click();
    await expect(button(p, "Decline")).toBeVisible();
    await expect(p.locator(".orderrow")).toHaveCount(0);
    await p.getByRole("button", { name: /Place order/ }).click();
    await expect(p.locator(".orderrow")).toContainText("Placed");
    await expect(button(g, "Forget group")).toBeVisible();
    await button(g, "Forget group").click();
    await button(g, "Close").click();
    await button(g, "Open cart").click();
    await expect(g.getByRole("dialog")).toContainText("Your cart is empty");
    await button(p, "Group order").click();
    await p.getByLabel("Group restaurant").selectOption("R001");
    await button(p, "Create group").click();
    await button(p, "Revoke link & end group").click();
    await expect(button(p, "Create group")).toBeVisible();
  } finally {
    await g.close();
  }
});

test("speech adapter handles denial, stop, editable drafts and no automatic approval", async ({
  page: p,
}) => {
  await p.addInitScript(() => {
    class Recognition {
      start() {
        Object.assign(window, { rec: this });
      }
      abort() {}
    }
    Object.defineProperty(window, "SpeechRecognition", {
      value: Recognition,
      configurable: true,
    });
    Object.defineProperty(window, "speechSynthesis", {
      value: {
        cancel() {},
        speak(x: SpeechSynthesisUtterance) {
          Object.assign(window, { spoken: x.text });
        },
      },
    });
  });
  await home(p);
  const begin = async () => {
    await button(p, "Dictate message").click();
    await button(p, "Start listening").click();
    await expect(button(p, "Stop listening")).toBeVisible();
  };
  const speech = (text: string) =>
    p.evaluate(
      (text) =>
        (window as any).rec.onresult({ results: [[{ transcript: text }]] }),
      text,
    );
  await begin();
  await p.evaluate(() => (window as any).rec.onerror({ error: "not-allowed" }));
  await expect(p.getByRole("status")).toContainText("denied");
  await button(p, "Dismiss voice notice").click();
  await expect(p.getByRole("status")).toHaveCount(0);
  await begin();
  await p.evaluate(() =>
    (window as any).rec.onerror({ error: "audio-capture" }),
  );
  await expect(p.getByRole("status")).toContainText("No microphone found");
  await begin();
  await p.evaluate(() => (window as any).rec.onerror({ error: "network" }));
  await expect(p.getByRole("status")).toContainText("unreachable");
  await begin();
  await expect(button(p, "Stop listening")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await button(p, "Stop listening").click();
  await speech("Order D0001");
  await expect(p.getByLabel("Message Genie")).toHaveValue("");
  await begin();
  await speech("Order D0001");
  await expect(p.getByLabel("Message Genie")).toHaveValue("Order D0001");
  await expect(p.locator(".userbubble")).toHaveCount(0);
  await button(p, "Send message").click();
  await expect(button(p, "Decline")).toBeVisible();
  await button(p, "Read reply aloud").click();
  expect(await p.evaluate(() => (window as any).spoken)).toContain("₹343");
  await button(p, "Stop reading").click();
  await begin();
  await speech("yes");
  await expect(p.getByLabel("Message Genie")).toHaveValue("yes");
  await expect(button(p, "Decline")).toBeVisible();
  await expect(p.locator(".orderrow")).toHaveCount(0);
  await p.getByLabel("Message Genie").fill("no");
  await button(p, "Send message").click();
  await expect(p.locator(".answer").last()).toContainText("stopped checkout");
  await p.evaluate(() => {
    for (const k of ["SpeechRecognition", "webkitSpeechRecognition"])
      Object.defineProperty(window, k, { value: undefined });
  });
  await button(p, "Dictate message").click();
  await button(p, "Start listening").click();
  await expect(p.getByRole("status")).toContainText("unavailable");
  await expect(p.getByLabel("Message Genie")).toBeEditable();
});

test("meal periods use IST and rank different open dishes", async ({
  page: p,
}) => {
  await home(p);
  await expect(p.getByRole("heading", { name: "Lunch picks" })).toBeVisible();
  const first = await p.locator(".dish strong").first().textContent();
  await p.evaluate(() => {
    const now = Date.now;
    Date.now = () => now() + 5 * 3600000;
  });
  await expect(p.getByRole("heading", { name: "Snack picks" })).toBeVisible();
  await expect(p.locator(".dish strong").first()).not.toHaveText(first!);
});
