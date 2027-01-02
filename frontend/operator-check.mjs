// Run only against an isolated private test workspace with synthetic fixtures.
import { chromium, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
const baseURL = "http://127.0.0.1:18081";
const token = process.env.API_KEY;
if (!token) throw Error("Set API_KEY in the test environment");
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ baseURL });
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText(
    "Operator bearer token required",
  );
  await page.getByRole("button", { name: /Guest analyst/ }).click();
  await page.getByLabel("Bearer token").fill(token);
  await page.getByText("Use token").click();
  await expect(page.getByText("Private sensor workspace.")).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Replay demo traffic/ }),
  ).toBeDisabled();
  await page.getByText("Data pipelines", { exact: true }).first().click();
  await page
    .locator("input[type=file]")
    .setInputFiles({
      name: "demo.jsonl",
      mimeType: "application/x-ndjson",
      buffer: readFileSync(process.argv[2]),
    });
  await expect(page.getByRole("status")).toContainText("Sensor data queued");
  await expect(page.locator(".job").first()).toContainText("completed", {
    timeout: 20000,
  });
  await page.getByRole("button", { name: /Threat alerts/ }).click();
  await page.locator("tbody tr").filter({hasText:"open"})
    .getByRole("button", { name: /Investigate flow/ })
    .first()
    .click();
  await page.getByRole("button", { name: "Acknowledge" }).click();
  await expect(page.getByRole("dialog")).toContainText("acknowledged");
  await page.getByRole("button", { name: "Resolve alert" }).click();
  await expect(page.getByRole("dialog")).toContainText("resolved");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: /Operator session/ }).click();
  await page.getByText("End operator session").click();
  await expect(page.getByRole("alert")).toContainText(
    "Operator bearer token required",
  );
  console.log(
    "PASS private login, upload, worker, investigation, acknowledgement, resolution and logout",
  );
} finally {
  await browser.close();
}
