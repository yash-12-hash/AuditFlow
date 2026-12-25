"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FlaskConical } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/ui/StatusBadge";
import {
  Button,
  EmptyState,
  PageHeader,
  SectionTitle,
  SurfaceCard,
} from "@/components/ui/Primitives";
import { apiFetch, downloadAuthorizedFile } from "@/lib/api";

export default function AssetTraceResearchPage() {
  const qc = useQueryClient();
  const { data: runs = [], isLoading } = useQuery({
    queryKey: ["at-research-runs"],
    queryFn: () => apiFetch<any[]>("/assettrace/research/runs"),
  });

  const runMut = useMutation({
    mutationFn: () => apiFetch<any>("/assettrace/research/run?seed=42", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["at-research-runs"] }),
  });

  const latest = runs[0];

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="AssetTrace 2.0 Research & DSA Benchmarks"
          description="Reproducible evaluation of Adaptive Multimodal Matching, Ablation Studies, Min-Heap Scheduling, Constraint-Aware Routing, and Tamper Detection."
          actions={
            <div className="flex flex-wrap gap-2">
              {latest && (
                <>
                  <Button
                    variant="secondary"
                    onClick={() =>
                      downloadAuthorizedFile(
                        `/assettrace/research/runs/${latest.id}/export?format=csv`,
                        `assettrace-bench-${latest.id.slice(0, 8)}.csv`
                      )
                    }
                  >
                    <Download className="w-4 h-4" aria-hidden="true" /> Export CSV
                  </Button>
                  <Button
                    variant="secondary"
                    onClick={() =>
                      downloadAuthorizedFile(
                        `/assettrace/research/runs/${latest.id}/export?format=json`,
                        `assettrace-bench-${latest.id.slice(0, 8)}.json`
                      )
                    }
                  >
                    <Download className="w-4 h-4" aria-hidden="true" /> Export JSON
                  </Button>
                </>
              )}
              <Button onClick={() => runMut.mutate()} disabled={runMut.isPending}>
                <FlaskConical className="w-4 h-4" aria-hidden="true" />
                {runMut.isPending ? "Running Suite..." : "Run Reproducible Suite"}
              </Button>
            </div>
          }
        />

        {isLoading ? (
          <div className="text-sm text-[var(--text-muted)]">Loading benchmark runs...</div>
        ) : !latest ? (
          <SurfaceCard>
            <EmptyState
              title="No AssetTrace benchmark runs recorded yet"
              description='Click "Run Reproducible Suite" to execute matching baselines, ablations, scheduling, routing, custody tamper tests, and DSA scaling.'
            />
          </SurfaceCard>
        ) : (
          <div className="space-y-6">
            <SurfaceCard>
              <SectionTitle>Matching Baselines &amp; Ablation Study (80 Synthetic Records, Seed {latest.random_seed})</SectionTitle>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-left text-[var(--text-muted)]">
                      <th className="py-2 pr-4">Method / Ablation</th>
                      <th className="py-2 pr-4">Precision@1</th>
                      <th className="py-2 pr-4">Recall@5</th>
                      <th className="py-2 pr-4">MRR</th>
                      <th className="py-2">Avg Query (ms)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {Object.entries(latest.results.matching_and_ablation).map(([k, v]: [string, any]) => (
                      <tr key={k}>
                        <td className="py-2.5 pr-4 font-medium text-[var(--text-primary)]">{k}</td>
                        <td className="py-2.5 pr-4 font-mono text-[var(--text-primary)]">{v.precision_at_1}</td>
                        <td className="py-2.5 pr-4 font-mono text-[var(--text-primary)]">{v.recall_at_5}</td>
                        <td className="py-2.5 pr-4 font-mono text-[var(--text-primary)]">{v.mrr}</td>
                        <td className="py-2.5 font-mono text-[var(--text-secondary)]">{v.avg_query_ms}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </SurfaceCard>

            <div className="grid md:grid-cols-3 gap-4">
              <SurfaceCard className="space-y-2 text-xs">
                <SectionTitle>Min-Heap Scheduling vs FIFO</SectionTitle>
                <div className="text-[var(--text-secondary)]">
                  FIFO Mean Critical Wait:{" "}
                  <strong className="text-[var(--text-primary)]">
                    {latest.results.scheduling.FIFO.mean_critical_wait_units}
                  </strong>
                </div>
                <div className="text-[var(--text-secondary)]">
                  Dynamic Min-Heap Critical Wait:{" "}
                  <strong className="text-[var(--text-primary)]">
                    {latest.results.scheduling.Dynamic_Risk_MinHeap.mean_critical_wait_units}
                  </strong>
                </div>
                <div className="text-[var(--text-secondary)]">
                  Starvation Count:{" "}
                  <strong className="text-[var(--text-primary)]">
                    {latest.results.scheduling.Dynamic_Risk_MinHeap.starvation_count}
                  </strong>
                </div>
              </SurfaceCard>

              <SurfaceCard className="space-y-2 text-xs">
                <SectionTitle>Custody Tamper Detection</SectionTitle>
                <div className="flex items-center justify-between">
                  <span className="text-[var(--text-secondary)]">Detection Rate</span>
                  <StatusBadge
                    status="PASS"
                    label={`${latest.results.custody_integrity.tamper_detection_rate * 100}%`}
                  />
                </div>
                {Object.entries(latest.results.custody_integrity.attacks).map(([atk, ok]: [string, any]) => (
                  <div key={atk} className="text-[var(--text-muted)]">
                    • {atk.replace(/_/g, " ")}: <strong className="text-[var(--text-primary)]">{ok ? "Caught" : "Missed"}</strong>
                  </div>
                ))}
              </SurfaceCard>

              <SurfaceCard className="space-y-2 text-xs">
                <SectionTitle>Constraint-Aware Routing</SectionTitle>
                <div className="text-[var(--text-secondary)]">
                  Distance-Only: {latest.results.routing_and_dsa_scaling.routing.distance_only_path.join(" -> ")}
                </div>
                <div className="text-[var(--text-primary)] font-medium">
                  Constraint-Aware: {latest.results.routing_and_dsa_scaling.routing.constraint_aware_path.join(" -> ")}
                </div>
                <div className="text-[var(--text-muted)]">
                  Excluded: {latest.results.routing_and_dsa_scaling.routing.excluded_reasons.join("; ")}
                </div>
              </SurfaceCard>
            </div>

            <SurfaceCard>
              <SectionTitle>DSA Scaling (100 → 1,000 → 5,000 Records)</SectionTitle>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-left text-[var(--text-muted)]">
                      <th className="py-2 pr-4">Records</th>
                      <th className="py-2 pr-4">Index Build (ms)</th>
                      <th className="py-2 pr-4">200 Lookups + Prefix (ms)</th>
                      <th className="py-2 pr-4">Load Factor</th>
                      <th className="py-2">Hash Collisions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {latest.results.routing_and_dsa_scaling.dsa_scaling.map((row: any) => (
                      <tr key={row.records}>
                        <td className="py-2.5 pr-4 font-medium text-[var(--text-primary)]">{row.records}</td>
                        <td className="py-2.5 pr-4 font-mono text-[var(--text-secondary)]">{row.index_build_ms}</td>
                        <td className="py-2.5 pr-4 font-mono text-[var(--text-secondary)]">{row.batch_200_lookup_prefix_ms}</td>
                        <td className="py-2.5 pr-4 font-mono text-[var(--text-secondary)]">{row.hashmap_load_factor}</td>
                        <td className="py-2.5 font-mono text-[var(--text-secondary)]">{row.hashmap_collisions}</td>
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
