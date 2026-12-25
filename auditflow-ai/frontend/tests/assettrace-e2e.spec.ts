import { expect, test } from "@playwright/test";

test("AssetTrace 2.0 full recovery E2E: report, match, claim, approve, QR handover, custody & research", async ({
  page,
}) => {
  const email = `at_e2e_${Date.now()}@example.com`;

  await page.goto("/register");
  await page.getByPlaceholder("Asha Verma").fill("AssetTrace E2E");
  await page.getByPlaceholder("asha@globaltrade.in").fill(email);
  await page.getByPlaceholder("Minimum 8 characters").fill("StrongPass123!");
  await page.getByPlaceholder("Global Trade Logistics").fill("AssetTrace E2E Campus");
  await page.getByRole("button", { name: "Create Workspace" }).click();
  await page.waitForURL("**/dashboard", { timeout: 15_000 });

  // Navigate to AssetTrace Hub
  await page.goto("/assettrace");
  await expect(page.getByText("AssetTrace 2.0 — Lost & Found Hub")).toBeVisible();

  // Register Found Asset
  await page.getByRole("button", { name: "Register Found Asset" }).click();
  await page.locator("#f-tag").fill("AST-E2E-001");
  await page.locator("#f-brand").fill("Dell");
  await page.locator("#f-model").fill("XPS 13");
  await page.locator("#f-color").fill("Black");
  await page.locator("#f-serial").fill("SN-E2E-777");
  await page.locator("#f-title").fill("Black Dell XPS 13 E2E");
  await page.locator("#f-desc").fill("Found near library second floor desk");
  await page.getByRole("button", { name: "Register Asset" }).click();
  await expect(page.getByText("AST-E2E-001")).toBeVisible({ timeout: 10_000 });

  // Report Lost Item
  await page.getByRole("button", { name: "Report Lost Item" }).click();
  await page.locator("#lost-brand").fill("Dell");
  await page.locator("#lost-model").fill("XPS 13");
  await page.locator("#lost-color").fill("Black");
  await page.locator("#lost-title").fill("Black Dell XPS 13 lost at library");
  await page.locator("#lost-desc").fill("Left near library second floor reading table");
  await page.getByRole("button", { name: "Submit Lost Report" }).click();
  await expect(page.getByText("Black Dell XPS 13 lost at library")).toBeVisible({ timeout: 10_000 });

  // Multimodal Matching
  await page.goto("/assettrace/matching");
  await page.getByRole("button", { name: "Run AMRS Matching" }).click();
  await expect(page.getByText("AMRS Score")).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText("AST-E2E-001")).toBeVisible();

  // Submit Ownership Claim
  await page.getByRole("button", { name: "Submit Ownership Claim" }).first().click();
  await page.locator("input[placeholder='SN-XPS13-8842']").fill("SN-E2E-777");
  await page.locator("input[placeholder='Invoice # or unique inner mark...']").fill("Serial SN-E2E-777 matches box");
  await page.getByRole("button", { name: "Submit Protected Claim" }).click();
  await expect(page.getByText(/Ownership claim submitted/i)).toBeVisible({ timeout: 10_000 });

  // Claims Console -> Approve -> Generate QR -> Redeem Handover
  await page.goto("/assettrace/claims");
  await expect(page.getByText("AST-E2E-001")).toBeVisible({ timeout: 10_000 });
  await page.getByRole("button", { name: "Approve Claim" }).first().click();
  await expect(page.getByRole("button", { name: "Generate Handover QR" })).toBeVisible({ timeout: 10_000 });
  await page.getByRole("button", { name: "Generate Handover QR" }).click();
  await expect(page.getByText(/Single-Use Handover QR/i)).toBeVisible({ timeout: 10_000 });

  await page.getByRole("button", { name: "Complete Atomic Handover" }).click();
  await expect(page.getByText(/handover completed \(RETURNED\)/i)).toBeVisible({ timeout: 10_000 });

  // Custody Integrity Verification
  await page.goto("/assettrace/custody");
  await expect(page.getByText("Chain & HMAC Valid")).toBeVisible({ timeout: 10_000 });

  // Research Benchmark Execution
  await page.goto("/assettrace/research");
  await page.getByRole("button", { name: "Run Reproducible Suite" }).click();
  await expect(page.getByText("P1_adaptive_multimodal")).toBeVisible({ timeout: 10_000 });
});
