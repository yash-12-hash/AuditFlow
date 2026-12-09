import Link from "next/link";
import { ArrowRight, CheckCircle2, FileSearch, ShieldCheck } from "lucide-react";

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[var(--bg-app)] text-[var(--text-primary)] flex flex-col">
      <header className="border-b border-[var(--border)] bg-[var(--bg-surface)]">
        <div className="px-6 py-4 flex items-center justify-between max-w-6xl w-full mx-auto">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[var(--accent)] flex items-center justify-center font-semibold text-white text-sm">
              A
            </div>
            <span className="font-semibold text-base tracking-tight text-[var(--text-primary)]">
              AuditFlow AI
            </span>
          </div>
          <div className="flex items-center gap-3">
            <Link
              href="/login"
              className="px-3.5 py-2 text-sm font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] rounded-lg hover:bg-[var(--bg-surface-secondary)] transition-colors"
            >
              Sign In
            </Link>
            <Link
              href="/register"
              className="px-4 py-2 text-sm font-medium rounded-lg bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white transition-colors"
            >
              Create Workspace
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-6 py-16 sm:py-20">
        <div className="max-w-3xl space-y-6">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[var(--accent-subtle)] border border-[var(--accent-subtle-border)] text-xs text-[var(--accent-text)] font-medium">
            Pre-Filing International Trade Document Verification
          </div>
          <h1 className="text-3xl sm:text-5xl font-semibold tracking-tight leading-tight text-[var(--text-primary)]">
            Explainable Cross-Document Compliance Verification for Trade Teams
          </h1>
          <p className="text-base sm:text-lg text-[var(--text-secondary)] leading-relaxed">
            AuditFlow AI combines native PDF &amp; OCR extraction, structured normalization, and
            deterministic verification rules (R1–R10) to surface quantity, origin, weight, HS code,
            and party discrepancies before formal customs filing.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/register"
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-[var(--accent)] hover:bg-[var(--accent-hover)] font-medium text-sm text-white transition-colors"
            >
              Get Started <ArrowRight className="w-4 h-4" aria-hidden="true" />
            </Link>
            <Link
              href="/login"
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] hover:bg-[var(--bg-surface-secondary)] font-medium text-sm text-[var(--text-primary)] transition-colors"
            >
              Sign In to Organization
            </Link>
          </div>
        </div>

        <div className="grid md:grid-cols-3 gap-6 mt-14">
          <div className="p-6 rounded-xl bg-[var(--bg-surface)] border border-[var(--border)] space-y-2.5">
            <FileSearch className="w-5 h-5 text-[var(--accent-text)]" aria-hidden="true" />
            <h2 className="font-semibold text-base text-[var(--text-primary)]">
              Document Intelligence &amp; OCR
            </h2>
            <p className="text-sm text-[var(--text-secondary)]">
              Extracts Commercial Invoices, Packing Lists, Bills of Lading, and Certificates of
              Origin with page-level provenance and bounding-box evidence.
            </p>
          </div>
          <div className="p-6 rounded-xl bg-[var(--bg-surface)] border border-[var(--border)] space-y-2.5">
            <CheckCircle2 className="w-5 h-5 text-[var(--status-pass-text)]" aria-hidden="true" />
            <h2 className="font-semibold text-base text-[var(--text-primary)]">
              10 Deterministic Rules
            </h2>
            <p className="text-sm text-[var(--text-secondary)]">
              Transparent PASS / FAIL / REVIEW evaluations across completeness, origin, quantity,
              weight, certificate validity, HS format, parties, and chronology.
            </p>
          </div>
          <div className="p-6 rounded-xl bg-[var(--bg-surface)] border border-[var(--border)] space-y-2.5">
            <ShieldCheck className="w-5 h-5 text-[var(--status-review-text)]" aria-hidden="true" />
            <h2 className="font-semibold text-base text-[var(--text-primary)]">
              Human-in-the-Loop &amp; Audit Trail
            </h2>
            <p className="text-sm text-[var(--text-secondary)]">
              Split-screen document comparison, immutable version history, correction requests, and
              exportable PDF/CSV/JSON verification reports.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}
