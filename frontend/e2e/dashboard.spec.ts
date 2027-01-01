import { test, expect } from "@playwright/test";
test("replay, investigate explanations, filter traffic, inspect models and pipeline progress", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Your network, in focus." }),
  ).toBeVisible();
  await expect(page.getByText("System connected")).toBeVisible();
  await page.getByRole("button", { name: "Replay demo traffic" }).click();
  await expect(page.getByRole("status")).toContainText("500 synthetic flows");
  await expect(page.locator("tbody tr").first()).toBeVisible({
    timeout: 30000,
  });
  await page
    .getByRole("button", { name: /Investigate flow/ })
    .first()
    .click();
  await expect(
    page.getByRole("dialog", { name: "Flow investigation" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Why this prediction?" }),
  ).toBeVisible();
  await expect(page.locator(".shap > div")).toHaveCount(6);
  await page.getByRole("button", { name: "Close investigation" }).click();
  await page
    .getByRole("button", { name: "Traffic explorer", exact: true })
    .click();
  await page
    .getByRole("textbox", { name: "Search IP address" })
    .fill("192.0.2.");
  await expect(page.locator("tbody tr").first()).toContainText("192.0.2.");
  await page
    .getByRole("combobox", { name: "Severity filter" })
    .selectOption("critical");
  await expect(page.locator("tbody tr").first()).toContainText("critical");
  await page
    .getByRole("button", { name: "Models & drift", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Binary confusion matrix" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Feature shift monitor" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Data pipelines", exact: true })
    .click();
  await expect(
    page.getByText("completed", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "CICIDS2017", exact: true }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});
test("mobile navigation and overflow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Your network, in focus." }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page
    .getByRole("button", { name: "Data pipelines", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Data pipelines", exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
});
