"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/ui/StatusBadge";
import {
  Button,
  EmptyState,
  INPUT_CLASSES,
  PageHeader,
  SELECT_CLASSES,
  SurfaceCard,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

export default function FindingsPage() {
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [reason, setReason] = useState("Reviewed supporting evidence");

  const { data, isLoading } = useQuery({
    queryKey: ["findings", statusFilter, severityFilter],
    queryFn: () => {
      const params = new URLSearchParams();
      if (statusFilter) params.set("status", statusFilter);
      if (severityFilter) params.set("severity", severityFilter);
      return apiFetch<{ items: any[]; total: number }>(`/findings?${params.toString()}`);
    },
  });

  const reviewMut = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: string }) =>
      apiFetch(`/findings/${id}/review`, {
        method: "POST",
        body: JSON.stringify({ decision, reason }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["findings"] }),
  });

  const items = data?.items || [];

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Findings & Review"
          description="Inspect evidence-backed discrepancies and record human-in-the-loop review decisions."
          actions={
            <div className="flex flex-wrap gap-2">
              <label htmlFor="finding-status-filter" className="sr-only">
                Filter findings by status
              </label>
              <select
                id="finding-status-filter"
                aria-label="Filter findings by status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className={SELECT_CLASSES}
              >
                <option value="">All statuses</option>
                <option value="open">Open</option>
                <option value="in_review">In Review</option>
                <option value="resolved">Resolved</option>
                <option value="accepted_risk">Accepted Risk</option>
                <option value="reopened">Reopened</option>
              </select>

              <label htmlFor="finding-severity-filter" className="sr-only">
                Filter findings by severity
              </label>
              <select
                id="finding-severity-filter"
                aria-label="Filter findings by severity"
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                className={SELECT_CLASSES}
              >
                <option value="">All severities</option>
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
          }
        />

        <div className="flex flex-wrap items-center gap-3">
          <label htmlFor="default-review-reason" className="text-xs font-medium text-[var(--text-secondary)]">
            Default Review Reason:
          </label>
          <input
            id="default-review-reason"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className={`${INPUT_CLASSES} max-w-md`}
          />
        </div>

        {isLoading ? (
          <div className="text-sm text-[var(--text-muted)]">Loading findings...</div>
        ) : items.length === 0 ? (
          <SurfaceCard>
            <EmptyState
              title="No discrepancy findings match the current filter"
              description="Try clearing the status or severity filter, or run verification on a shipment."
            />
          </SurfaceCard>
        ) : (
          <div className="space-y-4">
            {items.map((f) => (
              <SurfaceCard key={f.id} className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <StatusBadge
                      status={f.severity}
                      label={`${f.rule_code} · ${f.severity.toUpperCase()}`}
                    />
                    <span className="font-semibold text-sm text-[var(--text-primary)]">
                      {f.title}
                    </span>
                  </div>
                  <div className="flex items-center gap-3">
                    <Link
                      href={`/shipments/${f.shipment_id}`}
                      className="text-xs font-medium text-[var(--accent-text)] hover:underline"
                    >
                      View Shipment
                    </Link>
                    <StatusBadge status={f.status} />
                  </div>
                </div>

                <p className="text-sm text-[var(--text-secondary)]">{f.explanation}</p>

                <div className="grid sm:grid-cols-3 gap-3 text-xs bg-[var(--bg-surface-secondary)] border border-[var(--border)] p-3 rounded-lg">
                  <div>
                    <span className="text-[var(--text-muted)]">Expected: </span>
                    <span className="font-medium text-[var(--text-primary)]">
                      {f.expected_value || "—"}
                    </span>
                  </div>
                  <div>
                    <span className="text-[var(--text-muted)]">Observed: </span>
                    <span className="font-medium text-[var(--text-primary)]">
                      {f.observed_value || "—"}
                    </span>
                  </div>
                  <div>
                    <span className="text-[var(--text-muted)]">Difference: </span>
                    <span className="font-mono text-[var(--text-primary)]">
                      {f.absolute_difference || "—"} ({f.relative_difference || "—"})
                    </span>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2 pt-1">
                  <Button
                    variant="success"
                    size="sm"
                    onClick={() => reviewMut.mutate({ id: f.id, decision: "resolved" })}
                  >
                    Mark Resolved
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => reviewMut.mutate({ id: f.id, decision: "accepted_risk" })}
                  >
                    Accept Risk
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => reviewMut.mutate({ id: f.id, decision: "reopened" })}
                  >
                    Reopen
                  </Button>
                </div>
              </SurfaceCard>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
