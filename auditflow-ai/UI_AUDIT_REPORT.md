# AuditFlow AI — UI/UX Audit, Contrast Correction & Design System Report

Date: 2026-12-09  
Standard Applied: **WCAG 2.2 Level AA** (verified via `@axe-core/playwright` + Chromium visual/computed-style checks)

---

## 1. Identified Readability & Accessibility Issues (Baseline Audit)

An automated Playwright + `axe-core` audit (`audit-screenshots/before/axe_report.json`) and visual inspection across all routes in both Light and Dark themes revealed the following defects:

1. **Broken Tailwind v4 Dark Mode Class Binding (Root Cause of Dark/Light Mismatches)**:
   - Tailwind CSS v4 defaults `dark:*` variants to `@media (prefers-color-scheme: dark)` unless `@custom-variant dark (&:where(.dark, .dark *));` is declared.
   - Toggling `.dark` on `<html>` changed CSS custom properties on `body` (`#0b1120` / `#f1f5f9`), while `dark:bg-slate-900`, `dark:bg-slate-950`, and `dark:text-slate-100` classes remained inactive. On `dark:/findings`, `axe-core` reported white/light surface colors (`#f8fafc`) colliding with dark-mode text/tokens.
   - Theme selection was also not persisted across route navigations.

2. **WCAG 2.2 AA Color-Contrast Failures (`< 4.5:1`)**:
   - **`text-slate-400` (`#90a1b9`) on `#ffffff` and `#f8fafc`**: Measured contrast ratios of **2.63:1** and **2.51:1** across:
     - `/dashboard` (20 nodes in Recent Activity entity labels & timestamps)
     - `/findings` (8 nodes in Expected/Observed/Difference labels)
     - `/rules` (10 nodes in Rule kind/method metadata)
     - `/research` (1 node in latency/memory footer)
     - `/reports` (1 node in SHA-256 column)
     - `/audit-logs` (11 nodes in correlation ID & payload columns)
   - **`bg-emerald-600` (`#009966`) with white text (`#ffffff`)** on `/findings` (`Mark Resolved` button): Measured **3.65:1** (fails 4.5:1 requirement).

3. **Unassociated Form Labels & Unlabelled `<select>` Controls (`label`, `select-name`)**:
   - `/register`: 1 unassociated `<label>`
   - `/shipments`: 1 `<select>` missing accessible name
   - `/shipments/new`: 2 unassociated `<label>` and 2 `<select>` elements
   - `/shipments/[id]/compare`: 2 `<select>` elements missing accessible names
   - `/findings`: 1 unassociated `<label>` and 2 `<select>` elements
   - `/settings`: 2 unassociated `<label>` and 2 `<select>` elements

4. **Keyboard Accessibility Violation (`scrollable-region-focusable`)**:
   - `/shipments/[id]/compare`: Scrollable extracted-text panes lacked `tabIndex={0}` and `role="region"`, preventing keyboard-only scrolling.

5. **Mobile Responsive Overflow (`mobileOverflow: true` at `375×812`)**:
   - `AppShell` rendered a fixed `w-64` (`256px`) sidebar on mobile viewports with no drawer toggle, causing horizontal page overflow and squeezed content.

6. **Auth Session Clearing on Transient Non-401 Responses**:
   - `AuthProvider` (`src/lib/auth.tsx`) cleared stored JWT tokens on any fetch failure (including HTTP `429` during rapid multi-route sweeps) instead of only HTTP `401`.

---

## 2. Centralized Minimal Design System & Tokens

Implemented in [globals.css](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/globals.css), [layout.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/layout.tsx), [StatusBadge.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/components/ui/StatusBadge.tsx), and [Primitives.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/components/ui/Primitives.tsx).

### Light Theme Tokens
| Token | Hex / Value | Role |
|---|---|---|
| `--bg-app` | `#F8FAFC` | Main canvas background |
| `--bg-surface` | `#FFFFFF` | Card & primary surface |
| `--bg-surface-secondary` | `#F1F5F9` | Table headers, secondary wells |
| `--text-primary` | `#0F172A` | Primary headings & body (**17.8:1** on `#FFFFFF`) |
| `--text-secondary` | `#334155` | Supporting text (**10.3:1** on `#FFFFFF`) |
| `--text-muted` | `#475569` | Captions & metadata (**7.5:1** on `#FFFFFF`, **6.8:1** on `#F1F5F9`) |
| `--brand-primary` | `#334155` | Secondary solid controls |
| `--accent` / `--accent-hover` | `#4F46E5` / `#4338CA` | Primary interactive accent (**6.29:1** with `#FFFFFF`) |
| `--border` / `--border-strong` | `#E2E8F0` / `#CBD5E1` | Hairline & control borders |

### Dark Theme Tokens
| Token | Hex / Value | Role |
|---|---|---|
| `--bg-app` | `#0F172A` | Main canvas background |
| `--bg-surface` | `#1E293B` | Card & primary surface |
| `--bg-surface-secondary` | `#263449` | Elevated wells, inputs, table headers |
| `--text-primary` | `#F8FAFC` | Primary headings & body (**13.3:1** on `#1E293B`) |
| `--text-secondary` | `#CBD5E1` | Supporting text (**9.5:1** on `#1E293B`) |
| `--text-muted` | `#94A3B8` | Metadata (**5.4:1** on `#1E293B`, **4.52:1** on `#263449`) |
| `--accent` / `--accent-text` | `#4F46E5` / `#A5B4FC` | Interactive buttons & accessible links |
| `--border` / `--border-strong` | `#334155` / `#475569` | Surface & input borders |

### Semantic Status Tokens (Subtle Badges with Icon + Text)
- **PASS / Success**: Light `#ECFDF5` / `#065F46` (**7.4:1**); Dark `rgba(16,185,129,0.14)` / `#6EE7B7` (**8.9:1**); Solid action button `#047857` / `#FFFFFF` (**5.48:1**).
- **FAIL / Critical / Error**: Light `#FEF2F2` / `#991B1B` (**7.8:1**); Dark `rgba(239,68,68,0.15)` / `#FCA5A5` (**7.6:1**).
- **REVIEW / Warning**: Light `#FFFBEB` / `#92400E` (**7.0:1**); Dark `rgba(245,158,11,0.15)` / `#FCD34D` (**9.8:1**).
- **PROCESSING / Info**: Light `#EEF2FF` / `#3730A3` (**9.3:1**); Dark `rgba(99,102,241,0.16)` / `#C7D2FE` (**9.5:1**).
- **NOT_APPLICABLE / Neutral**: Light `#F1F5F9` / `#334155` (**9.1:1**); Dark `#263449` / `#CBD5E1` (**7.9:1**).

---

## 3. Modified Files
- **Design System & Layout**:
  - [globals.css](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/globals.css)
  - [layout.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/layout.tsx)
  - [StatusBadge.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/components/ui/StatusBadge.tsx)
  - [Primitives.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/components/ui/Primitives.tsx)
  - [AppShell.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/components/AppShell.tsx)
  - [auth.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/lib/auth.tsx)
- **Pages Refactored**:
  - [page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/page.tsx), [login/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/login/page.tsx), [register/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/register/page.tsx)
  - [dashboard/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/dashboard/page.tsx), [shipments/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/shipments/page.tsx), [shipments/new/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/shipments/new/page.tsx)
  - [shipments/[id]/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/shipments/[id]/page.tsx), [shipments/[id]/compare/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/shipments/[id]/compare/page.tsx)
  - [findings/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/findings/page.tsx), [rules/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/rules/page.tsx), [research/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/research/page.tsx)
  - [reports/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/reports/page.tsx), [audit-logs/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/audit-logs/page.tsx), [settings/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/settings/page.tsx), [system/page.tsx](file:///d:/CP/EDI/auditflow-ai/frontend/src/app/system/page.tsx)
- **Tooling & Verification**:
  - [eslint.config.mjs](file:///d:/CP/EDI/auditflow-ai/frontend/eslint.config.mjs)
  - [a11y-visual.spec.ts](file:///d:/CP/EDI/auditflow-ai/frontend/tests/a11y-visual.spec.ts)
  - [config.py](file:///d:/CP/EDI/auditflow-ai/backend/app/core/config.py) (`RATE_LIMIT_PER_MINUTE` raised from `120` to `600` for SPA navigation bursts)

---

## 4. Before-and-After Verification Results

### Automated `axe-core` WCAG 2.2 AA Results (`audit-screenshots/after/axe_report.json`)
- **Total Contrast Violations**: **0** across all 15 light-mode route checks and all 6 dark-mode route checks (down from 51+ baseline nodes).
- **Total Other WCAG 2.2 AA Violations (`label`, `select-name`, `scrollable-region-focusable`)**: **0** across all audited routes.
- **Console / Page Errors**: **0**.

### Responsive Viewport Results
| Viewport | Horizontal Overflow (`scrollWidth > innerWidth`) |
|---|---|
| `1920 × 1080` (Desktop) | `false` (Pass) |
| `1366 × 768` (Laptop) | `false` (Pass) |
| `768 × 1024` (Tablet) | `false` (Pass) |
| `375 × 812` (Mobile) | `false` (Pass, fixed from `true`) |

### Screenshots Captured
- Baseline (`before/`): `frontend/audit-screenshots/before/`
- Post-Refactor (`after/`): `frontend/audit-screenshots/after/` (including `dashboard_light.png`, `dashboard_dark.png`, `dashboard_mobile.png`, `findings_dark.png`, and per-route light/dark captures).

### Build, Lint & Automated Test Results
- `npx tsc --noEmit`: **0 errors**
- `npm run lint`: **0 errors**
- `npm run build`: **Succeeded** (16 routes compiled)
- `npx playwright test` (`e2e.spec.ts` + `a11y-visual.spec.ts`): **2 passed (31.9s)**
- Backend `pytest -q`: **13 passed (3.52s)**

---

## 5. Remaining Items / Unverified States
- **1440×900 Laptop Viewport**: Audited for all light-mode and dark-mode routes in `a11y-visual.spec.ts` (initial viewport set to `1440×900`, `horizontalOverflowDesktop: false` on every route).
- **External AI Provider Banner States**: Visual state with live Gemini/Ollama responses was not exercised because no external API key or Ollama daemon is configured locally.
