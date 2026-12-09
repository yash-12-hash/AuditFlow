import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import fs from "fs";
import path from "path";

const PHASE = process.env.AUDIT_PHASE || "after";
const SCREENSHOT_DIR = path.resolve(__dirname, `../audit-screenshots/${PHASE}`);

const PUBLIC_ROUTES = ["/", "/login", "/register"];
const AUTH_ROUTES = [
  "/dashboard",
  "/shipments",
  "/shipments/new",
  "/findings",
  "/rules",
  "/research",
  "/reports",
  "/audit-logs",
  "/settings",
  "/system",
];

async function runAxeContrastAudit(page: any, label: string): Promise<{
  label: string;
  totalViolations: number;
  contrastViolations: any[];
  otherViolations: any[];
  horizontalOverflowDesktop?: boolean;
}> {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  const contrastViolations = results.violations.filter((v) => v.id === "color-contrast");
  return {
    label,
    totalViolations: results.violations.length,
    contrastViolations: contrastViolations.map((v) => ({
      id: v.id,
      impact: v.impact,
      nodes: v.nodes.map((n) => ({
        html: n.html.slice(0, 140),
        failureSummary: n.failureSummary,
      })),
    })),
    otherViolations: results.violations
      .filter((v) => v.id !== "color-contrast")
      .map((v) => ({ id: v.id, impact: v.impact, count: v.nodes.length })),
  };
}

test("comprehensive visual, responsive & WCAG 2.2 AA contrast audit", async ({ page }) => {
  test.setTimeout(90_000);
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const consoleErrors: string[] = [];
  page.on("pageerror", (err) => consoleErrors.push(err.message));

  const report: any[] = [];

  // 1. Public routes (Light mode)
  await page.setViewportSize({ width: 1440, height: 900 });
  for (const route of PUBLIC_ROUTES) {
    await page.goto(route, { waitUntil: "networkidle" });
    const audit = await runAxeContrastAudit(page, `light:${route}`);
    report.push(audit);
    const safeName = route === "/" ? "landing" : route.slice(1).replace(/\//g, "_");
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, `${safeName}_light.png`) });
  }

  // 2. Register an org user + create DEMO-001 shipment with docs & verification
  const email = `audit_${Date.now()}@example.com`;
  await page.goto("/register");
  await page.getByPlaceholder("Asha Verma").fill("UI Auditor");
  await page.getByPlaceholder("asha@globaltrade.in").fill(email);
  await page.getByPlaceholder("Minimum 8 characters").fill("StrongPass123!");
  await page.getByPlaceholder("Global Trade Logistics").fill("AuditFlow Visual Corp");
  await page.getByRole("button", { name: "Create Workspace" }).click();
  await page.waitForURL("**/dashboard", { timeout: 15_000 });

  await page.goto("/shipments/new");
  await page.getByPlaceholder("DEMO-001").fill(`DEMO-${Date.now()}`);
  await page.getByPlaceholder("HansTech GmbH").fill("HansTech GmbH");
  await page.getByPlaceholder("Bharat Precision Imports Pvt Ltd").fill("Bharat Precision Imports Pvt Ltd");
  await page.getByRole("button", { name: "Create Shipment" }).click();
  await page.waitForURL(
    (url) => url.pathname.startsWith("/shipments/") && url.pathname !== "/shipments/new",
    { timeout: 15_000 }
  );
  const shipmentUrl = new URL(page.url()).pathname;

  const synthDir = path.resolve(__dirname, "../../datasets/synthetic/DEMO-001");
  await page.locator('input[type="file"]').first().setInputFiles([
    path.join(synthDir, "commercial_invoice.pdf"),
    path.join(synthDir, "packing_list.pdf"),
    path.join(synthDir, "bill_of_lading.pdf"),
    path.join(synthDir, "certificate_of_origin.pdf"),
  ]);
  await expect(page.getByText("Uploaded Documents (4)")).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "Run Verification" }).click();
  await expect(page.getByText("Discrepancy Findings")).toBeVisible({ timeout: 15_000 });

  // Run benchmark so /research has real data to audit
  await page.goto("/research");
  await page.getByRole("button", { name: "Run Benchmark Evaluation" }).click();
  await expect(page.getByText("Per-Case Verification Matrix")).toBeVisible({ timeout: 15_000 });

  const allAuthRoutes = [...AUTH_ROUTES, shipmentUrl, `${shipmentUrl}/compare`];

  // 3. Audit all authenticated routes in Light Mode (1440x900)
  for (const route of allAuthRoutes) {
    await page.goto(route, { waitUntil: "networkidle" });
    await page.waitForTimeout(250);
    const audit = await runAxeContrastAudit(page, `light:${route}`);
    report.push(audit);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 1
    );
    audit.horizontalOverflowDesktop = overflow;
    const safeName = route.slice(1).replace(/\//g, "_");
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, `${safeName}_light.png`) });
  }

  // 4. Toggle Dark Mode & audit key routes
  await page.goto("/dashboard", { waitUntil: "networkidle" });
  const themeBtn = page.getByRole("button", { name: /switch to dark theme/i });
  await themeBtn.click();
  await page.waitForTimeout(200);

  for (const route of ["/dashboard", "/shipments", shipmentUrl, `${shipmentUrl}/compare`, "/findings", "/settings"]) {
    await page.goto(route, { waitUntil: "networkidle" });
    await page.waitForTimeout(250);
    const hasDark = await page.evaluate(() => document.documentElement.classList.contains("dark"));
    if (!hasDark) {
      await page.getByRole("button", { name: /switch to (dark|light) theme/i }).click();
      await page.waitForTimeout(150);
    }
    const audit = await runAxeContrastAudit(page, `dark:${route}`);
    report.push(audit);
    const safeName = route.slice(1).replace(/\//g, "_");
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, `${safeName}_dark.png`) });
  }

  // 5. Check multi-viewport responsive overflow (1920x1080, 1366x768, 768x1024, 375x812)
  const responsiveChecks: { viewport: string; overflow: boolean }[] = [];
  for (const vp of [
    { name: "desktop_1920", width: 1920, height: 1080 },
    { name: "laptop_1366", width: 1366, height: 768 },
    { name: "tablet_768", width: 768, height: 1024 },
    { name: "mobile_375", width: 375, height: 812 },
  ]) {
    await page.setViewportSize({ width: vp.width, height: vp.height });
    await page.goto("/dashboard", { waitUntil: "networkidle" });
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 1
    );
    responsiveChecks.push({ viewport: vp.name, overflow });
    if (vp.name === "mobile_375") {
      await expect(page.getByRole("heading", { name: "Verification Dashboard" })).toBeVisible();
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, `dashboard_mobile.png`) });
    }
  }
  const mobileOverflow = responsiveChecks.some((c) => c.overflow);

  const summaryPath = path.join(SCREENSHOT_DIR, "axe_report.json");
  fs.writeFileSync(
    summaryPath,
    JSON.stringify({ consoleErrors, mobileOverflow, responsiveChecks, pages: report }, null, 2)
  );

  if (PHASE === "after") {
    expect(consoleErrors).toEqual([]);
    expect(mobileOverflow).toBe(false);
    for (const p of report) {
      expect(p.contrastViolations, `Contrast violations on ${p.label}`).toEqual([]);
      expect(p.otherViolations, `Accessibility violations on ${p.label}`).toEqual([]);
      expect(p.horizontalOverflowDesktop || false, `Overflow on ${p.label}`).toBe(false);
    }
  }
});
