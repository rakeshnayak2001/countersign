import { expect, test, type Page } from "@playwright/test";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

test.beforeEach(async ({ request, page }) => {
  await expect(async () => expect((await request.post(`${API}/reset`)).ok()).toBeTruthy()).toPass();
  page.on("pageerror", (error) => { throw error; });
});

async function handOver(page: Page, about: string) {
  await page.goto("/desk");
  await page.getByRole("link", { name: about }).first().click();
  await page.getByRole("button", { name: "Hand it to the agents" }).click();
}

test("a routine invoice is paid without a person", async ({ page }) => {
  await handOver(page, "A routine invoice");
  await expect(page.getByText("in the mock ledger.").first()).toBeVisible({ timeout: 20_000 });
  await expect(page.getByRole("heading", { name: "Why it stopped" })).toHaveCount(0);
});

test("new bank details need a reason, a tick and a signature", async ({ page }) => {
  await handOver(page, "New bank details");
  const sign = page.getByRole("button", { name: "Sign and pay" });
  await sign.click({ timeout: 30_000 });
  await expect(page.getByRole("alert").filter({ hasText: "Type how you checked" })).toBeVisible();
  await page.getByLabel("How did you check this?").fill("Called the vendor");
  await page.getByLabel("I checked the details myself").check();
  await sign.click();
  await expect(page.getByText(/^Paid\./)).toBeVisible({ timeout: 20_000 });
});

test("a step marks its values on the invoice", async ({ page }) => {
  await handOver(page, "New bank details");
  await page.getByRole("button", { name: /Matcher/ }).click({ timeout: 30_000 });
  await expect(page.locator("[data-mark=bank_account]")).toBeVisible();
});

test("ask, then edit and approve an email", async ({ page }) => {
  await handOver(page, "Charges more than we agreed");
  const card = page.getByRole("region", { name: "Send this email" });
  await card.getByRole("button", { name: "Ask the agents" }).click({ timeout: 30_000 });
  await card.getByLabel("Your question").fill("Do we know this vendor?");
  await card.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("Asked: Do we know this vendor?")).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("This vendor has been with us since")).toBeVisible({ timeout: 20_000 });
  await card.getByRole("button", { name: "Edit" }).click();
  await card.getByLabel("Message").fill("Please check the price.");
  await card.getByRole("button", { name: "Sign and send" }).click();
  await expect(page.getByText("A question was written to")).toBeVisible({ timeout: 20_000 });
});

test("reject from the keyboard", async ({ page }) => {
  await handOver(page, "Looks familiar");
  await page.getByRole("button", { name: "Edit" }).focus({ timeout: 40_000 });
  await page.keyboard.press("r");
  await page.keyboard.type("Already paid");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Rejected. Nothing was paid.")).toBeVisible({ timeout: 20_000 });
});

test("replay steps through the record", async ({ page }) => {
  await handOver(page, "A routine invoice");
  await page.getByRole("link", { name: "Replay it step by step" }).click({ timeout: 20_000 });
  await expect(page.getByText(/^1 of/)).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("heading", { name: "Matcher" })).toBeVisible();
});

test("the server being down is explained", async ({ page }) => {
  await page.route(`${API}/**`, (route) => route.abort());
  await page.goto("/desk");
  await expect(page.getByRole("alert").filter({ hasText: "did not answer" })).toBeVisible();
});
