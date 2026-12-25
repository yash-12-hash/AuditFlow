"use client";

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
import { EmptyState, PageHeader, SectionTitle, SurfaceCard } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

const CHART_TOOLTIP_STYLE = {
  backgroundColor: "var(--bg-surface)",
  borderColor: "var(--border-strong)",
  borderRadius: "8px",
  color: "var(--text-primary)",
  fontSize: "12px",
};

export default function AssetTraceAnalyticsPage() {
  const { data, isLoading } = useQuery({
    queryKey: ["at-analytics"],
    queryFn: () => apiFetch<any>("/assettrace/analytics/summary"),
  });

  const m = data?.metrics;

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Loss Prevention & Hotspot Analytics"
          description="Aggregated institutional loss patterns, recovery rates, and historical-frequency baselines (no individual profiling)."
        />

        {isLoading || !m ? (
          <div className="text-sm text-[var(--text-muted)]">Loading aggregated analytics...</div>
        ) : (
          <>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <SurfaceCard className="p-4">
                <div className="text-xs text-[var(--text-muted)]">Found Assets</div>
                <div className="text-2xl font-semibold text-[var(--text-primary)] mt-1">{m.total_found_assets}</div>
              </SurfaceCard>
              <SurfaceCard className="p-4">
                <div className="text-xs text-[var(--text-muted)]">Recovery Rate</div>
                <div className="text-2xl font-semibold text-[var(--text-primary)] mt-1">{m.recovery_rate_pct}%</div>
              </SurfaceCard>
              <SurfaceCard className="p-4">
                <div className="text-xs text-[var(--text-muted)]">Unclaimed Inventory</div>
                <div className="text-2xl font-semibold text-[var(--text-primary)] mt-1">{m.unclaimed_inventory}</div>
              </SurfaceCard>
              <SurfaceCard className="p-4">
                <div className="text-xs text-[var(--text-muted)]">Pending Claims</div>
                <div className="text-2xl font-semibold text-[var(--text-primary)] mt-1">{m.pending_verification_workload}</div>
              </SurfaceCard>
            </div>

            <div className="grid lg:grid-cols-2 gap-6">
              <SurfaceCard>
                <SectionTitle>Frequently Lost Categories</SectionTitle>
                {data.lost_by_category.length === 0 ? (
                  <EmptyState title="No category data yet" />
                ) : (
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={data.lost_by_category}>
                        <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                        <XAxis dataKey="category" tick={{ fontSize: 11, fill: "var(--chart-axis)" }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "var(--chart-axis)" }} />
                        <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                        <Bar dataKey="count" name="Reports" fill="var(--chart-primary)" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </SurfaceCard>

              <SurfaceCard>
                <SectionTitle>Campus Loss Hotspots (Aggregate)</SectionTitle>
                {data.loss_hotspots.length === 0 ? (
                  <EmptyState title="No location hotspot data yet" />
                ) : (
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={data.loss_hotspots}>
                        <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                        <XAxis dataKey="location" tick={{ fontSize: 11, fill: "var(--chart-axis)" }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "var(--chart-axis)" }} />
                        <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                        <Bar dataKey="count" name="Lost Reports" fill="var(--chart-secondary)" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </SurfaceCard>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
