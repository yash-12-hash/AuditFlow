"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { AlertBanner, StatusBadge } from "@/components/ui/StatusBadge";
import { EmptyState, PageHeader, SectionTitle, SurfaceCard } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

interface DashboardSummary {
  metrics: {
    total_shipments: number;
    awaiting_processing: number;
    completed_verification_runs: number;
    requiring_review: number;
    open_discrepancies: number;
    high_priority_findings: number;
    documents_processed: number;
    recently_corrected_documents: number;
  };
  shipment_status_distribution: { status: string; count: number }[];
  discrepancies_by_category: { category: string; count: number }[];
  processing_jobs_status: Record<string, number>;
  recent_shipments: {
    id: string;
    reference_number: string;
    direction: string;
    exporter_name: string;
    importer_name: string;
    status: string;
    created_at: string;
  }[];
  recent_activities: {
    id: string;
    action: string;
    entity_type: string;
    created_at: string;
  }[];
}

const CHART_TOOLTIP_STYLE = {
  backgroundColor: "var(--bg-surface)",
  borderColor: "var(--border-strong)",
  borderRadius: "8px",
  color: "var(--text-primary)",
  fontSize: "12px",
};

export default function DashboardPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => apiFetch<DashboardSummary>("/dashboard/summary"),
  });

  const m = data?.metrics;

  const cards = [
    { label: "Total Shipments", value: m?.total_shipments ?? 0 },
    { label: "Awaiting Processing", value: m?.awaiting_processing ?? 0 },
    { label: "Verification Runs", value: m?.completed_verification_runs ?? 0 },
    { label: "Requiring Review", value: m?.requiring_review ?? 0 },
    { label: "Open Discrepancies", value: m?.open_discrepancies ?? 0 },
    { label: "High-Priority Findings", value: m?.high_priority_findings ?? 0 },
    { label: "Documents Processed", value: m?.documents_processed ?? 0 },
    { label: "Corrected Versions", value: m?.recently_corrected_documents ?? 0 },
  ];

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Verification Dashboard"
          description="Live database-driven overview of shipments, documents, and compliance findings."
          actions={
            <Link
              href="/shipments/new"
              className="inline-flex items-center justify-center px-4 py-2 rounded-lg bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-[var(--accent-fg)] text-sm font-medium transition-colors"
            >
              + New Shipment
            </Link>
          }
        />

        {isLoading && (
          <div className="text-sm text-[var(--text-muted)]">Loading dashboard metrics...</div>
        )}
        {error && <AlertBanner tone="fail">Failed to load dashboard data.</AlertBanner>}

        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {cards.map((c) => (
            <SurfaceCard key={c.label} className="p-4">
              <div className="text-xs font-medium text-[var(--text-muted)]">{c.label}</div>
              <div className="text-2xl font-semibold tracking-tight text-[var(--text-primary)] mt-1">
                {c.value}
              </div>
            </SurfaceCard>
          ))}
        </div>

        <div className="grid lg:grid-cols-2 gap-6">
          <SurfaceCard>
            <SectionTitle>Shipment Status Distribution</SectionTitle>
            {data && data.shipment_status_distribution.length > 0 ? (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.shipment_status_distribution}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                    <XAxis
                      dataKey="status"
                      tick={{ fontSize: 11, fill: "var(--chart-axis)" }}
                      stroke="var(--chart-grid)"
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fontSize: 11, fill: "var(--chart-axis)" }}
                      stroke="var(--chart-grid)"
                    />
                    <Tooltip
                      contentStyle={CHART_TOOLTIP_STYLE}
                      itemStyle={{ color: "var(--text-primary)" }}
                      labelStyle={{ color: "var(--text-secondary)", fontWeight: 600 }}
                    />
                    <Bar dataKey="count" name="Shipments" fill="var(--chart-primary)" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState
                title="No shipments recorded yet"
                description="Create a shipment to view status distribution."
              />
            )}
          </SurfaceCard>

          <SurfaceCard>
            <SectionTitle>Discrepancies by Rule Category</SectionTitle>
            {data && data.discrepancies_by_category.length > 0 ? (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.discrepancies_by_category}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                    <XAxis
                      dataKey="category"
                      tick={{ fontSize: 11, fill: "var(--chart-axis)" }}
                      stroke="var(--chart-grid)"
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fontSize: 11, fill: "var(--chart-axis)" }}
                      stroke="var(--chart-grid)"
                    />
                    <Tooltip
                      contentStyle={CHART_TOOLTIP_STYLE}
                      itemStyle={{ color: "var(--text-primary)" }}
                      labelStyle={{ color: "var(--text-secondary)", fontWeight: 600 }}
                    />
                    <Bar dataKey="count" name="Findings" fill="var(--chart-secondary)" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState
                title="No discrepancies recorded yet"
                description="Run verification on a shipment to populate rule category counts."
              />
            )}
          </SurfaceCard>
        </div>

        <div className="grid lg:grid-cols-3 gap-6">
          <SurfaceCard className="lg:col-span-2">
            <SectionTitle>Recent Shipments</SectionTitle>
            {data && data.recent_shipments.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-left text-xs font-medium text-[var(--text-muted)]">
                      <th className="pb-2.5 pr-4">Reference</th>
                      <th className="pb-2.5 pr-4">Direction</th>
                      <th className="pb-2.5 pr-4">Exporter</th>
                      <th className="pb-2.5 pr-4">Importer</th>
                      <th className="pb-2.5">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {data.recent_shipments.map((s) => (
                      <tr key={s.id} className="hover:bg-[var(--bg-surface-secondary)] transition-colors">
                        <td className="py-3 pr-4 font-medium">
                          <Link
                            href={`/shipments/${s.id}`}
                            className="text-[var(--accent-text)] hover:underline"
                          >
                            {s.reference_number}
                          </Link>
                        </td>
                        <td className="py-3 pr-4 uppercase text-xs text-[var(--text-secondary)]">
                          {s.direction}
                        </td>
                        <td className="py-3 pr-4 text-[var(--text-primary)]">{s.exporter_name}</td>
                        <td className="py-3 pr-4 text-[var(--text-secondary)]">{s.importer_name}</td>
                        <td className="py-3">
                          <StatusBadge status={s.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <EmptyState
                title="No shipments yet"
                description='Click "+ New Shipment" to create your first trade verification record.'
              />
            )}
          </SurfaceCard>

          <SurfaceCard>
            <SectionTitle>Recent Activity</SectionTitle>
            {data && data.recent_activities.length > 0 ? (
              <ul className="space-y-3 text-xs">
                {data.recent_activities.map((a) => (
                  <li
                    key={a.id}
                    className="flex items-start justify-between gap-3 pb-2.5 border-b border-[var(--border)] last:border-0 last:pb-0"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-[var(--text-primary)] truncate">
                        {a.action}
                      </div>
                      <div className="text-[var(--text-muted)]">{a.entity_type}</div>
                    </div>
                    <span className="text-[var(--text-muted)] shrink-0 tabular-nums">
                      {new Date(a.created_at).toLocaleTimeString()}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="No recent activity" />
            )}
          </SurfaceCard>
        </div>
      </div>
    </AppShell>
  );
}
