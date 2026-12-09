import { expect, test } from "@playwright/test";
import path from "path";

test("full user journey: register, create shipment, upload DEMO-001 docs, verify, inspect findings", async ({
  page,
}) => {
  const uniqueEmail = `e2e_${Date.now()}@example.com`;

  await page.goto("/");
  await expect(page.getByText("Explainable Cross-Document Compliance Verification")).toBeVisible();

  await page.goto("/register");
  await page.getByPlaceholder("Asha Verma").fill("E2E Reviewer");
  await page.getByPlaceholder("asha@globaltrade.in").fill(uniqueEmail);
  await page.getByPlaceholder("Minimum 8 characters").fill("StrongPass123!");
  await page.getByPlaceholder("Global Trade Logistics").fill("E2E Trade Corp");
  await page.getByRole("button", { name: "Create Workspace" }).click();

  await page.waitForURL("**/dashboard", { timeout: 15_000 });
  await expect(page.getByText("Verification Dashboard")).toBeVisible();

  await page.goto("/shipments/new");
  await page.getByPlaceholder("DEMO-001").fill(`DEMO-${Date.now()}`);
  await page.getByPlaceholder("HansTech GmbH").fill("HansTech GmbH");
  await page.getByPlaceholder("Bharat Precision Imports Pvt Ltd").fill("Bharat Precision Imports Pvt Ltd");
  await page.getByRole("button", { name: "Create Shipment" }).click();

  await page.waitForURL("**/shipments/*", { timeout: 15_000 });
  await expect(page.getByText("Upload Trade Documents")).toBeVisible();

  // Upload DEMO-001 synthetic PDFs
  const synthDir = path.resolve(__dirname, "../../datasets/synthetic/DEMO-001");
  const fileInput = page.locator('input[type="file"]').first();
  await fileInput.setInputFiles([
    path.join(synthDir, "commercial_invoice.pdf"),
    path.join(synthDir, "packing_list.pdf"),
    path.join(synthDir, "bill_of_lading.pdf"),
    path.join(synthDir, "certificate_of_origin.pdf"),
  ]);

  await expect(page.getByText("Uploaded Documents (4)")).toBeVisible({ timeout: 15_000 });

  await page.getByRole("button", { name: "Run Verification" }).click();
  await expect(page.getByText("Discrepancy Findings")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/R3/i).first()).toBeVisible();
  await expect(page.getByText(/R2/i).first()).toBeVisible();

  // Navigate to research page and run benchmark
  await page.goto("/research");
  await page.getByRole("button", { name: "Run Benchmark Evaluation" }).click();
  await expect(page.getByText("Per-Case Verification Matrix")).toBeVisible({ timeout: 15_000 });
});
