"use client";

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { EmptyState, PageHeader, SurfaceCard } from "@/components/ui/Primitives";
import { apiFetch, downloadAuthorizedFile } from "@/lib/api";

export default function ReportsPage() {
  const { data: reports = [], isLoading } = useQuery({
    queryKey: ["reports-list"],
    queryFn: () => apiFetch<any[]>("/reports"),
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Verification Reports"
          description="Download generated PDF, CSV, and JSON pre-filing verification reports."
        />

        <SurfaceCard padded={false} className="overflow-hidden">
          {isLoading ? (
            <div className="p-8 text-sm text-[var(--text-muted)]">Loading reports...</div>
          ) : reports.length === 0 ? (
            <EmptyState
              title="No reports generated yet"
              description="Open a shipment and export a PDF, CSV, or JSON verification report."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-[var(--bg-surface-secondary)] text-xs font-medium text-[var(--text-secondary)] text-left border-b border-[var(--border)]">
                  <tr>
                    <th className="px-4 py-3">Report ID</th>
                    <th className="px-4 py-3">Shipment</th>
                    <th className="px-4 py-3">Format</th>
                    <th className="px-4 py-3">SHA-256</th>
                    <th className="px-4 py-3">Generated</th>
                    <th className="px-4 py-3 text-right">Download</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {reports.map((r) => (
                    <tr key={r.id}>
                      <td className="px-4 py-3 font-mono text-xs text-[var(--text-primary)]">
                        {r.id.slice(0, 8)}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-[var(--text-secondary)]">
                        {r.shipment_id.slice(0, 8)}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={r.format.toUpperCase()} tone="neutral" showIcon={false} />
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-[var(--text-muted)]">
                        {r.sha256_hash.slice(0, 12)}...
                      </td>
                      <td className="px-4 py-3 text-xs text-[var(--text-secondary)]">
                        {new Date(r.created_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() =>
                            downloadAuthorizedFile(
                              `/reports/${r.id}/download`,
                              `auditflow-report-${r.id.slice(0, 8)}.${r.format}`
                            )
                          }
                          className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent-text)] hover:underline cursor-pointer"
                        >
                          <Download className="w-3.5 h-3.5" aria-hidden="true" /> Download
                        </button>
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
