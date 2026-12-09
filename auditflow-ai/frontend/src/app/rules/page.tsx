"use client";

import { useQuery } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { PageHeader, SurfaceCard } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

export default function RulesPage() {
  const { data: rules = [], isLoading } = useQuery({
    queryKey: ["rules-catalogue"],
    queryFn: () => apiFetch<any[]>("/rules"),
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Verification Rule Catalogue (R1–R10)"
          description="Deterministic cross-document consistency and structural format rules executed on every verification run."
        />

        {isLoading ? (
          <div className="text-sm text-[var(--text-muted)]">Loading rule definitions...</div>
        ) : (
          <div className="grid md:grid-cols-2 gap-4">
            {rules.map((r) => (
              <SurfaceCard key={r.code} className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-sm text-[var(--accent-text)]">
                    {r.code} — {r.name}
                  </span>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={`v${r.version}`} tone="neutral" showIcon={false} />
                    <StatusBadge status={r.severity} />
                  </div>
                </div>
                <p className="text-sm text-[var(--text-secondary)]">{r.description}</p>
                <div className="text-xs text-[var(--text-muted)]">
                  Kind: {r.rule_kind.replace(/_/g, " ")} · Method: {r.comparison_method}
                </div>
              </SurfaceCard>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
