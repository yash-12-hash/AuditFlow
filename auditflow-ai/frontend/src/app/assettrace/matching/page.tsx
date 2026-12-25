"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { AlertBanner, StatusBadge } from "@/components/ui/StatusBadge";
import {
  Button,
  EmptyState,
  INPUT_CLASSES,
  PageHeader,
  SELECT_CLASSES,
  SectionTitle,
  SurfaceCard,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

export default function AssetTraceMatchingPage() {
  const qc = useQueryClient();
  const [selectedReportId, setSelectedReportId] = useState("");
  const [claimingAssetId, setClaimingAssetId] = useState<string | null>(null);
  const [evType, setEvType] = useState("serial_number");
  const [evSummary, setEvSummary] = useState("");
  const [evSerial, setEvSerial] = useState("");
  const [feedback, setFeedback] = useState<{ tone: "info" | "fail"; text: string } | null>(null);

  const { data: reports = [] } = useQuery({
    queryKey: ["at-lost"],
    queryFn: () => apiFetch<any[]>("/assettrace/lost-reports"),
  });

  const activeReportId = selectedReportId || reports[0]?.id || "";
  const activeReport = reports.find((r) => r.id === activeReportId);

  const { data: savedMatches = [] } = useQuery({
    queryKey: ["at-matches", activeReportId],
    queryFn: () => apiFetch<any[]>(`/assettrace/lost-reports/${activeReportId}/matches`),
    enabled: Boolean(activeReportId),
  });

  const matchMut = useMutation({
    mutationFn: () => apiFetch<any>(`/assettrace/lost-reports/${activeReportId}/match`, { method: "POST" }),
    onSuccess: () => {
      setFeedback({ tone: "info", text: "Adaptive Multimodal Recovery Scoring (AMRS) completed." });
      qc.invalidateQueries({ queryKey: ["at-matches", activeReportId] });
    },
    onError: (e: any) => setFeedback({ tone: "fail", text: e?.message || "Matching failed" }),
  });

  const claimMut = useMutation({
    mutationFn: (assetId: string) =>
      apiFetch<any>("/assettrace/claims", {
        method: "POST",
        body: JSON.stringify({
          found_asset_id: assetId,
          lost_report_id: activeReportId || null,
          evidence: [
            {
              evidence_type: evType,
              summary: evSummary || "Submitted ownership evidence",
              protected_payload: evSerial ? { serial_number: evSerial } : {},
            },
          ],
        }),
      }),
    onSuccess: (res) => {
      setClaimingAssetId(null);
      setEvSummary("");
      setEvSerial("");
      setFeedback({
        tone: "info",
        text: `Ownership claim submitted (Evidence assessment: ${res.evidence_decision}, Score: ${res.evidence_confidence_score}/100).`,
      });
    },
    onError: (e: any) => setFeedback({ tone: "fail", text: e?.message || "Claim submission failed" }),
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Adaptive Multimodal Matching & Explainability"
          description="Ranks found assets across Visual, Text (BM25), Location (Graph), Temporal, and Attribute modalities with missing-evidence weight renormalization."
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <label htmlFor="select-lost-report" className="sr-only">Select Lost Report</label>
              <select
                id="select-lost-report"
                aria-label="Select Lost Report"
                value={activeReportId}
                onChange={(e) => setSelectedReportId(e.target.value)}
                className={SELECT_CLASSES}
              >
                {reports.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.report_code} — {r.title}
                  </option>
                ))}
              </select>
              <Button onClick={() => matchMut.mutate()} disabled={!activeReportId || matchMut.isPending}>
                <Sparkles className="w-4 h-4" aria-hidden="true" />
                {matchMut.isPending ? "Scoring..." : "Run AMRS Matching"}
              </Button>
            </div>
          }
        />

        {feedback && <AlertBanner tone={feedback.tone}>{feedback.text}</AlertBanner>}

        {activeReport && (
          <SurfaceCard>
            <SectionTitle>Selected Lost Report ({activeReport.report_code})</SectionTitle>
            <div className="grid sm:grid-cols-4 gap-3 text-xs">
              <div><span className="text-[var(--text-muted)]">Category:</span> <strong className="text-[var(--text-primary)]">{activeReport.category}</strong></div>
              <div><span className="text-[var(--text-muted)]">Brand / Model:</span> <strong className="text-[var(--text-primary)]">{activeReport.brand || "—"} {activeReport.model || ""}</strong></div>
              <div><span className="text-[var(--text-muted)]">Color:</span> <strong className="text-[var(--text-primary)]">{activeReport.color || "—"}</strong></div>
              <div><span className="text-[var(--text-muted)]">Time Uncertain:</span> <strong className="text-[var(--text-primary)]">{activeReport.lost_time_uncertain ? "Yes" : "No"}</strong></div>
            </div>
            <p className="text-sm text-[var(--text-secondary)] mt-2">{activeReport.description}</p>
          </SurfaceCard>
        )}

        {savedMatches.length === 0 ? (
          <SurfaceCard>
            <EmptyState
              title="No match candidates computed yet"
              description='Click "Run AMRS Matching" to compute explainable multimodal similarity scores.'
            />
          </SurfaceCard>
        ) : (
          <div className="space-y-4">
            {savedMatches.map((m) => {
              const asset = m.found_asset;
              const mods = [
                { label: "Visual", val: m.visual_score },
                { label: "Text (BM25)", val: m.text_score },
                { label: "Location", val: m.location_score },
                { label: "Temporal", val: m.temporal_score },
                { label: "Attribute", val: m.attribute_score },
              ];
              return (
                <SurfaceCard key={asset.id} className="space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-[var(--accent-text)]">
                          {asset.asset_tag}
                        </span>
                        <span className="font-semibold text-base text-[var(--text-primary)]">
                          {asset.title}
                        </span>
                        <StatusBadge status={asset.status} />
                      </div>
                      <p className="text-xs text-[var(--text-secondary)]">{asset.description}</p>
                    </div>
                    <div className="flex items-center gap-3">
                      <div className="text-right">
                        <div className="text-xs text-[var(--text-muted)]">AMRS Score</div>
                        <div className="text-xl font-bold text-[var(--text-primary)] tabular-nums">
                          {(m.amrs_score * 100).toFixed(1)}%
                        </div>
                      </div>
                      <Button
                        size="sm"
                        onClick={() => setClaimingAssetId(claimingAssetId === asset.id ? null : asset.id)}
                      >
                        Submit Ownership Claim
                      </Button>
                    </div>
                  </div>

                  {/* Modality Contribution Bars */}
                  <div className="grid sm:grid-cols-5 gap-3">
                    {mods.map((mod) => (
                      <div key={mod.label} className="p-2.5 rounded-lg bg-[var(--bg-surface-secondary)] border border-[var(--border)]">
                        <div className="flex items-center justify-between text-xs mb-1.5">
                          <span className="text-[var(--text-secondary)] font-medium">{mod.label}</span>
                          <span className="font-mono text-[var(--text-primary)]">
                            {mod.val === null || mod.val === undefined ? "N/A" : `${(mod.val * 100).toFixed(0)}%`}
                          </span>
                        </div>
                        <div className="h-1.5 rounded-full bg-[var(--border-strong)] overflow-hidden">
                          <div
                            className="h-full bg-[var(--accent)]"
                            style={{ width: `${mod.val ? Math.round(mod.val * 100) : 0}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Explainability & Uncertainty */}
                  <div className="p-3.5 rounded-lg bg-[var(--bg-surface-secondary)] border border-[var(--border)] space-y-1.5 text-xs">
                    <div className="text-[var(--text-primary)] font-medium">{m.explanation}</div>
                    <div className="text-[var(--text-muted)]">{m.uncertainty_note}</div>
                    {m.missing_modalities?.length > 0 && (
                      <div className="text-[var(--status-review-text)]">
                        Missing modalities (renormalized): {m.missing_modalities.join(", ")}
                      </div>
                    )}
                  </div>

                  {/* Protected Evidence Claim Drawer */}
                  {claimingAssetId === asset.id && (
                    <div className="p-4 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] space-y-3">
                      <div className="text-xs font-semibold text-[var(--text-primary)]">
                        Independent Ownership Evidence Submission (Protected)
                      </div>
                      <div className="grid sm:grid-cols-3 gap-3">
                        <div>
                          <label htmlFor={`ev-type-${asset.id}`} className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                            Evidence Type
                          </label>
                          <select
                            id={`ev-type-${asset.id}`}
                            value={evType}
                            onChange={(e) => setEvType(e.target.value)}
                            className={`${SELECT_CLASSES} w-full text-xs`}
                          >
                            <option value="serial_number">Serial Number</option>
                            <option value="proof_of_purchase">Proof of Purchase</option>
                            <option value="prior_registration">Prior Registration</option>
                            <option value="distinguishing_trait">Private Distinguishing Trait</option>
                            <option value="supporting_doc">Supporting Document</option>
                          </select>
                        </div>
                        <div>
                          <label htmlFor={`ev-serial-${asset.id}`} className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                            Serial / Identifier (if applicable)
                          </label>
                          <input
                            id={`ev-serial-${asset.id}`}
                            value={evSerial}
                            onChange={(e) => setEvSerial(e.target.value)}
                            placeholder="SN-XPS13-8842"
                            className={`${INPUT_CLASSES} text-xs`}
                          />
                        </div>
                        <div>
                          <label htmlFor={`ev-sum-${asset.id}`} className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                            Evidence Summary
                          </label>
                          <input
                            id={`ev-sum-${asset.id}`}
                            value={evSummary}
                            onChange={(e) => setEvSummary(e.target.value)}
                            placeholder="Invoice # or unique inner mark..."
                            className={`${INPUT_CLASSES} text-xs`}
                          />
                        </div>
                      </div>
                      <div className="flex justify-end gap-2">
                        <Button variant="secondary" size="sm" onClick={() => setClaimingAssetId(null)}>
                          Cancel
                        </Button>
                        <Button size="sm" onClick={() => claimMut.mutate(asset.id)} disabled={claimMut.isPending}>
                          Submit Protected Claim
                        </Button>
                      </div>
                    </div>
                  )}
                </SurfaceCard>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
