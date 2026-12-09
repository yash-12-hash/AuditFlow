import React from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock,
  MinusCircle,
  XCircle,
} from "lucide-react";

export type SemanticTone = "pass" | "fail" | "review" | "info" | "neutral";

const STATUS_TONE_MAP: Record<string, SemanticTone> = {
  PASS: "pass",
  COMPLETED: "pass",
  VERIFIED_PASSED: "pass",
  APPROVED_INTERNAL: "pass",
  RESOLVED: "pass",
  EXECUTED: "pass",
  ACTIVE: "pass",

  FAIL: "fail",
  FAILED: "fail",
  ERROR: "fail",
  CRITICAL: "fail",
  HIGH: "fail",
  VERIFIED_FAILED: "fail",
  REJECTED_INTERNAL: "fail",

  REVIEW: "review",
  PENDING_REVIEW: "review",
  NEEDS_REVIEW: "review",
  NEEDS_CORRECTION: "review",
  MEDIUM: "review",
  OPEN: "review",
  REOPENED: "review",
  IN_REVIEW: "review",
  ACCEPTED_RISK: "review",

  PROCESSING: "info",
  EXTRACTING: "info",
  QUEUED: "info",
  RUNNING: "info",
  DOCUMENTS_UPLOADED: "info",

  NOT_APPLICABLE: "neutral",
  NOT_EXECUTED: "neutral",
  DRAFT: "neutral",
  ARCHIVED: "neutral",
  LOW: "neutral",
  INFORMATIONAL: "neutral",
  SKIPPED: "neutral",
  INACTIVE: "neutral",
};

const TONE_STYLES: Record<SemanticTone, string> = {
  pass: "bg-[var(--status-pass-bg)] border-[var(--status-pass-border)] text-[var(--status-pass-text)]",
  fail: "bg-[var(--status-fail-bg)] border-[var(--status-fail-border)] text-[var(--status-fail-text)]",
  review: "bg-[var(--status-review-bg)] border-[var(--status-review-border)] text-[var(--status-review-text)]",
  info: "bg-[var(--status-info-bg)] border-[var(--status-info-border)] text-[var(--status-info-text)]",
  neutral: "bg-[var(--status-neutral-bg)] border-[var(--status-neutral-border)] text-[var(--status-neutral-text)]",
};

function ToneIcon({ tone }: { tone: SemanticTone }) {
  const cls = "w-3.5 h-3.5 shrink-0";
  switch (tone) {
    case "pass":
      return <CheckCircle2 className={cls} aria-hidden="true" />;
    case "fail":
      return <XCircle className={cls} aria-hidden="true" />;
    case "review":
      return <AlertTriangle className={cls} aria-hidden="true" />;
    case "info":
      return <Clock className={cls} aria-hidden="true" />;
    default:
      return <MinusCircle className={cls} aria-hidden="true" />;
  }
}

export function StatusBadge({
  status,
  tone,
  label,
  showIcon = true,
  className = "",
}: {
  status: string;
  tone?: SemanticTone;
  label?: string;
  showIcon?: boolean;
  className?: string;
}) {
  const key = status.toUpperCase().replace(/\s+/g, "_");
  const resolvedTone = tone ?? STATUS_TONE_MAP[key] ?? "neutral";
  const display = label ?? status.replace(/_/g, " ");

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-xs font-medium tracking-tight whitespace-nowrap ${TONE_STYLES[resolvedTone]} ${className}`}
    >
      {showIcon && <ToneIcon tone={resolvedTone} />}
      <span>{display}</span>
    </span>
  );
}

export function AlertBanner({
  tone = "fail",
  children,
}: {
  tone?: SemanticTone;
  children: React.ReactNode;
}) {
  return (
    <div
      role="alert"
      className={`flex items-start gap-2.5 p-3.5 rounded-lg border text-sm ${TONE_STYLES[tone]}`}
    >
      <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}
