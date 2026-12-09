"use client";

import { useQuery } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import { AlertBanner } from "@/components/ui/StatusBadge";
import { EmptyState, PageHeader, SurfaceCard } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

export default function AuditLogsPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["audit-logs"],
    queryFn: () => apiFetch<{ items: any[]; total: number }>("/audit-logs"),
  });

  const items = data?.items || [];

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Audit Logs"
          description="Append-oriented trace of authentication, document versions, rule runs, and review decisions."
        />

        <SurfaceCard padded={false} className="overflow-hidden">
          {isLoading ? (
            <div className="p-8 text-sm text-[var(--text-muted)]">Loading audit events...</div>
          ) : error ? (
            <div className="p-4">
              <AlertBanner tone="fail">
                Access restricted or failed to load audit logs.
              </AlertBanner>
            </div>
          ) : items.length === 0 ? (
            <EmptyState title="No audit events recorded" />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-[var(--bg-surface-secondary)] text-[var(--text-secondary)] text-left border-b border-[var(--border)]">
                  <tr>
                    <th className="px-4 py-3">Timestamp</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Entity</th>
                    <th className="px-4 py-3">Correlation ID</th>
                    <th className="px-4 py-3">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {items.map((e) => (
                    <tr key={e.id}>
                      <td className="px-4 py-2.5 text-[var(--text-secondary)] whitespace-nowrap">
                        {new Date(e.created_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-2.5 font-medium text-[var(--text-primary)]">
                        {e.action}
                      </td>
                      <td className="px-4 py-2.5 text-[var(--text-secondary)]">
                        {e.entity_type} ({e.entity_id?.slice(0, 8) || "—"})
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[var(--text-muted)]">
                        {e.correlation_id?.slice(0, 8) || "—"}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[var(--text-muted)] max-w-xs truncate">
                        {e.after_state ? JSON.stringify(e.after_state) : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SurfaceCard>
      </div>
    </AppShell>
  );
}
