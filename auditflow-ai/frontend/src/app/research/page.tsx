"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskConical } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/ui/StatusBadge";
import {
  Button,
  EmptyState,
  PageHeader,
  SectionTitle,
  SurfaceCard,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

export default function ResearchPage() {
  const qc = useQueryClient();
  const { data: experiments = [], isLoading } = useQuery({
    queryKey: ["research-experiments"],
    queryFn: () => apiFetch<any[]>("/research/experiments"),
  });

  const runMut = useMutation({
    mutationFn: () => apiFetch<any>("/research/run", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["research-experiments"] }),
  });

  const latest = experiments[0];

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Research Evaluation"
          description="Reproducible benchmark evaluation on synthetic cases (DEMO-001 & C1–C7). No fabricated metrics."
          actions={
            <Button onClick={() => runMut.mutate()} disabled={runMut.isPending}>
              <FlaskConical className="w-4 h-4" aria-hidden="true" />
              {runMut.isPending ? "Executing Benchmark..." : "Run Benchmark Evaluation"}
            </Button>
          }
        />

        {isLoading ? (
          <div className="text-sm text-[var(--text-muted)]">Loading experiments...</div>
        ) : !latest ? (
          <SurfaceCard>
            <EmptyState
              title="No benchmark runs recorded yet"
              description='Click "Run Benchmark Evaluation" to execute Approach B and Approach C on DEMO-001 & C1–C7.'
            />
          </SurfaceCard>
        ) : (
          <div className="space-y-6">
            <div className="grid md:grid-cols-3 gap-4">
              {Object.entries(latest.results.approaches).map(([key, val]: [string, any]) => (
                <SurfaceCard key={key} className="space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-xs uppercase tracking-wide text-[var(--text-primary)]">
                      {key.replace(/_/g, " ")}
                    </span>
                    <StatusBadge status={val.status} />
                  </div>
                  {val.reason && <p className="text-xs text-[var(--text-muted)]">{val.reason}</p>}
                  {val.notes && <p className="text-xs text-[var(--text-secondary)]">{val.notes}</p>}
                  {val.metrics && (
                    <div className="pt-2 grid grid-cols-2 gap-2 text-xs text-[var(--text-secondary)]">
                      <div>
                        Accuracy:{" "}
                        <strong className="text-[var(--text-primary)]">
                          {(val.metrics.exact_state_accuracy * 100).toFixed(1)}%
                        </strong>
                      </div>
                      <div>
                        F1: <strong className="text-[var(--text-primary)]">{val.metrics.f1_score}</strong>
                      </div>
                      <div>
                        Precision:{" "}
                        <strong className="text-[var(--text-primary)]">{val.metrics.precision}</strong>
                      </div>
                      <div>
                        Recall:{" "}
                        <strong className="text-[var(--text-primary)]">{val.metrics.recall}</strong>
                      </div>
                    </div>
                  )}
                  {val.latency_ms !== undefined && (
                    <div className="text-xs text-[var(--text-muted)] pt-1">
                      Latency: {val.latency_ms} ms · Peak Mem: {val.peak_memory_kb} KB
                    </div>
                  )}
                </SurfaceCard>
              ))}
            </div>

            <SurfaceCard>
              <SectionTitle>Per-Case Verification Matrix</SectionTitle>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-left text-[var(--text-muted)]">
                      <th className="py-2.5 pr-4">Case ID</th>
                      <th className="py-2.5 pr-4">Expected R3 (Qty)</th>
                      <th className="py-2.5 pr-4">Observed R3</th>
                      <th className="py-2.5 pr-4">Expected R2 (Origin)</th>
                      <th className="py-2.5">Observed R2</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {latest.results.cases.map((c: any) => (
                      <tr key={c.case_id}>
                        <td className="py-2.5 pr-4 font-medium text-[var(--text-primary)]">
                          {c.case_id}
                        </td>
                        <td className="py-2.5 pr-4 text-[var(--text-secondary)]">
                          {c.expected.R3}
                        </td>
                        <td className="py-2.5 pr-4">
                          <StatusBadge status={c.observed_hybrid.R3} />
                        </td>
                        <td className="py-2.5 pr-4 text-[var(--text-secondary)]">
                          {c.expected.R2}
                        </td>
                        <td className="py-2.5">
                          <StatusBadge status={c.observed_hybrid.R2} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </SurfaceCard>
          </div>
        )}
      </div>
    </AppShell>
  );
}
