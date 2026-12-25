"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Route, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { AlertBanner, StatusBadge } from "@/components/ui/StatusBadge";
import {
  Button,
  EmptyState,
  PageHeader,
  SELECT_CLASSES,
  SectionTitle,
  SurfaceCard,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

export default function CustodyAndRoutingPage() {
  const qc = useQueryClient();
  const [selectedAssetId, setSelectedAssetId] = useState("");
  const [fromLoc, setFromLoc] = useState("");
  const [toLoc, setToLoc] = useState("");
  const [requireAccessible, setRequireAccessible] = useState(false);
  const [routeResult, setRouteResult] = useState<any | null>(null);
  const [msg, setMsg] = useState<{ tone: "info" | "fail"; text: string } | null>(null);

  const { data: foundRes } = useQuery({
    queryKey: ["at-found-all"],
    queryFn: () => apiFetch<{ items: any[] }>("/assettrace/found-assets"),
  });

  const { data: locations = [] } = useQuery({
    queryKey: ["at-locations"],
    queryFn: () => apiFetch<any[]>("/assettrace/locations"),
  });

  const { data: edges = [] } = useQuery({
    queryKey: ["at-edges"],
    queryFn: () => apiFetch<any[]>("/assettrace/edges"),
  });

  const assets = foundRes?.items || [];
  const activeAssetId = selectedAssetId || assets[0]?.id || "";
  const activeFrom = fromLoc || locations[0]?.id || "";
  const activeTo = toLoc || locations[locations.length - 1]?.id || "";

  const { data: custody } = useQuery({
    queryKey: ["at-custody", activeAssetId],
    queryFn: () => apiFetch<any>(`/assettrace/assets/${activeAssetId}/custody`),
    enabled: Boolean(activeAssetId),
  });

  const routeMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/assettrace/routes/calculate", {
        method: "POST",
        body: JSON.stringify({
          from_location_id: activeFrom,
          to_location_id: activeTo,
          require_accessible: requireAccessible,
        }),
      }),
    onSuccess: (res) => setRouteResult(res),
  });

  const toggleEdgeMut = useMutation({
    mutationFn: ({ id, is_open }: { id: string; is_open: boolean }) =>
      apiFetch(`/assettrace/edges/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_open }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["at-edges"] });
      if (activeFrom && activeTo) routeMut.mutate();
    },
  });

  const transferMut = useMutation({
    mutationFn: () =>
      apiFetch(`/assettrace/assets/${activeAssetId}/transfer`, {
        method: "POST",
        body: JSON.stringify({
          to_location_id: activeTo,
          notes: "Constraint-aware custody transfer",
        }),
      }),
    onSuccess: () => {
      setMsg({ tone: "info", text: "Asset transferred and SHA-256 custody event appended." });
      qc.invalidateQueries({ queryKey: ["at-custody", activeAssetId] });
    },
    onError: (e: any) => setMsg({ tone: "fail", text: e?.message || "Transfer failed" }),
  });

  const locName = (id: string) => locations.find((l) => l.id === id)?.name || id.slice(0, 8);

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Tamper-Evident Custody Ledger & Constraint-Aware Routing"
          description="Verify SHA-256 hash-chained custody records with HMAC checkpoints and compute feasible transfer routes via Dijkstra."
        />

        {msg && <AlertBanner tone={msg.tone}>{msg.text}</AlertBanner>}

        <div className="grid lg:grid-cols-2 gap-6">
          {/* Custody Ledger */}
          <SurfaceCard className="space-y-4">
            <SectionTitle
              right={
                custody?.integrity && (
                  <StatusBadge
                    status={custody.integrity.valid ? "VERIFIED_INTACT" : "TAMPER_DETECTED"}
                    tone={custody.integrity.valid ? "pass" : "fail"}
                    label={custody.integrity.valid ? "Chain & HMAC Valid" : "Tamper Detected"}
                  />
                )
              }
            >
              Hash-Chained Custody Timeline
            </SectionTitle>

            <div>
              <label htmlFor="custody-asset-select" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                Inspect Asset Custody Chain
              </label>
              <select
                id="custody-asset-select"
                value={activeAssetId}
                onChange={(e) => setSelectedAssetId(e.target.value)}
                className={`${SELECT_CLASSES} w-full`}
              >
                {assets.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.asset_tag} — {a.title} ({a.status})
                  </option>
                ))}
              </select>
            </div>

            {!custody || custody.events.length === 0 ? (
              <EmptyState title="No custody events recorded" />
            ) : (
              <div className="space-y-3">
                {custody.events.map((ev: any) => (
                  <div
                    key={ev.id}
                    className="p-3 rounded-lg bg-[var(--bg-surface-secondary)] border border-[var(--border)] text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--text-primary)]">
                        #{ev.sequence_num} · {ev.event_type}
                      </span>
                      <span className="text-[var(--text-muted)]">
                        {new Date(ev.event_timestamp).toLocaleString()}
                      </span>
                    </div>
                    <div className="text-[var(--text-secondary)]">{ev.notes}</div>
                    <div className="font-mono text-[11px] text-[var(--text-muted)] truncate">
                      Hash: {ev.event_hash}
                    </div>
                  </div>
                ))}
                <div className="flex items-center gap-2 text-xs text-[var(--status-pass-text)]">
                  <ShieldCheck className="w-4 h-4" aria-hidden="true" />
                  <span>
                    {custody.integrity.event_count} event(s) verified · Protected HMAC checkpoint:{" "}
                    {custody.integrity.checkpoint_verified ? "Valid" : "Mismatch"}
                  </span>
                </div>
              </div>
            )}
          </SurfaceCard>

          {/* Constraint-Aware Dijkstra Routing */}
          <SurfaceCard className="space-y-4">
            <SectionTitle>Constraint-Aware Custody Routing (Dijkstra)</SectionTitle>
            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor="route-from" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Origin Location
                </label>
                <select id="route-from" value={activeFrom} onChange={(e) => setFromLoc(e.target.value)} className={`${SELECT_CLASSES} w-full`}>
                  {locations.map((l) => (
                    <option key={l.id} value={l.id}>{l.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="route-to" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Destination Location
                </label>
                <select id="route-to" value={activeTo} onChange={(e) => setToLoc(e.target.value)} className={`${SELECT_CLASSES} w-full`}>
                  {locations.map((l) => (
                    <option key={l.id} value={l.id}>{l.name}</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="inline-flex items-center gap-2 text-xs text-[var(--text-primary)]">
                <input
                  type="checkbox"
                  checked={requireAccessible}
                  onChange={(e) => setRequireAccessible(e.target.checked)}
                  className="accent-[var(--accent)]"
                />
                Require accessible corridors only
              </label>
              <div className="flex gap-2">
                <Button size="sm" onClick={() => routeMut.mutate()} disabled={!activeFrom || !activeTo}>
                  <Route className="w-3.5 h-3.5" aria-hidden="true" />
                  Calculate Feasible Route
                </Button>
                <Button variant="secondary" size="sm" onClick={() => transferMut.mutate()} disabled={!activeAssetId || !activeTo}>
                  Execute Transfer
                </Button>
              </div>
            </div>

            {routeResult && (
              <div className="p-3.5 rounded-lg bg-[var(--bg-surface-secondary)] border border-[var(--border)] space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[var(--text-primary)]">Constraint-Aware Route</span>
                  <StatusBadge status={routeResult.constraint_aware.feasible ? "PASS" : "FAIL"} label={routeResult.constraint_aware.feasible ? "Feasible" : "Blocked"} />
                </div>
                <div className="text-[var(--text-primary)]">{routeResult.constraint_aware.explanation}</div>
                {routeResult.constraint_aware.feasible && (
                  <div className="text-[var(--text-secondary)]">
                    Distance: {routeResult.constraint_aware.total_distance_meters} m · Est. Time:{" "}
                    {routeResult.constraint_aware.total_estimated_minutes} min
                  </div>
                )}
                <div className="pt-2 border-t border-[var(--border)] text-[var(--text-muted)]">
                  Distance-Only Baseline: {routeResult.distance_only_baseline.path_names.join(" -> ") || "None"} (
                  {routeResult.distance_only_baseline.total_distance_meters} m)
                </div>
              </div>
            )}

            <div className="space-y-2">
              <div className="text-xs font-semibold text-[var(--text-secondary)]">
                Network Corridors (Toggle Open/Closed to test Dynamic Re-Routing)
              </div>
              <div className="space-y-1.5 max-h-48 overflow-y-auto" tabIndex={0} role="region" aria-label="Campus network corridors">
                {edges.map((e) => (
                  <div key={e.id} className="flex items-center justify-between p-2 rounded border border-[var(--border)] text-xs">
                    <span className="text-[var(--text-primary)]">
                      {locName(e.from_location_id)} ↔ {locName(e.to_location_id)} ({e.distance_meters}m)
                    </span>
                    <button
                      type="button"
                      onClick={() => toggleEdgeMut.mutate({ id: e.id, is_open: !e.is_open })}
                      className="text-xs font-medium text-[var(--accent-text)] hover:underline cursor-pointer"
                    >
                      {e.is_open ? "Open (Close)" : "Closed (Reopen)"}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </SurfaceCard>
        </div>
      </div>
    </AppShell>
  );
}
