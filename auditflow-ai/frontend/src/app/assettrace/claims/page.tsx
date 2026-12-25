"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, QrCode } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { AlertBanner, StatusBadge } from "@/components/ui/StatusBadge";
import {
  Button,
  EmptyState,
  INPUT_CLASSES,
  PageHeader,
  SectionTitle,
  SurfaceCard,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

export default function ClaimsAndHandoverPage() {
  const qc = useQueryClient();
  const [reviewReason, setReviewReason] = useState("Verified independent ownership evidence");
  const [redeemCode, setRedeemCode] = useState("");
  const [qrResult, setQrResult] = useState<any | null>(null);
  const [msg, setMsg] = useState<{ tone: "info" | "fail"; text: string } | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["at-claims"],
    queryFn: () => apiFetch<{ items: any[] }>("/assettrace/claims"),
  });

  const reviewMut = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: string }) =>
      apiFetch(`/assettrace/claims/${id}/review`, {
        method: "POST",
        body: JSON.stringify({ decision, reason: reviewReason }),
      }),
    onSuccess: () => {
      setMsg({ tone: "info", text: "Claim decision recorded in tamper-evident custody ledger." });
      qc.invalidateQueries({ queryKey: ["at-claims"] });
    },
    onError: (e: any) => setMsg({ tone: "fail", text: e?.message || "Review update failed" }),
  });

  const genTokenMut = useMutation({
    mutationFn: (claimId: string) =>
      apiFetch<any>(`/assettrace/claims/${claimId}/handover-token`, {
        method: "POST",
        body: JSON.stringify({ expires_in_minutes: 60 }),
      }),
    onSuccess: (res) => {
      setQrResult(res);
      setRedeemCode(res.fallback_code);
      setMsg({ tone: "info", text: `Single-use handover token generated (Fallback: ${res.fallback_code}).` });
      qc.invalidateQueries({ queryKey: ["at-claims"] });
    },
    onError: (e: any) => setMsg({ tone: "fail", text: e?.message || "Failed to generate token" }),
  });

  const redeemMut = useMutation({
    mutationFn: () =>
      apiFetch<any>("/assettrace/handover/redeem", {
        method: "POST",
        body: JSON.stringify(
          redeemCode.startsWith("AT-")
            ? { fallback_code: redeemCode }
            : { raw_token: redeemCode }
        ),
      }),
    onSuccess: (res) => {
      setQrResult(null);
      setRedeemCode("");
      setMsg({ tone: "info", text: `Asset ${res.asset_tag} handover completed (${res.asset_status}).` });
      qc.invalidateQueries({ queryKey: ["at-claims"] });
    },
    onError: (e: any) => setMsg({ tone: "fail", text: e?.message || "Token redemption rejected" }),
  });

  const claims = data?.items || [];

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Priority Claim Console & Secure QR Handover"
          description="Claims are ordered by the Dynamic Risk-Aware Min-Heap (criticality, aging, evidence readiness). Ownership verification remains independent of similarity."
        />

        {msg && <AlertBanner tone={msg.tone}>{msg.text}</AlertBanner>}

        {/* Staff QR / Fallback Code Redemption Panel */}
        <SurfaceCard className="space-y-4">
          <SectionTitle>Staff Handover Token Redemption</SectionTitle>
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex-1 min-w-[240px]">
              <label htmlFor="redeem-input" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                Scan QR Token or Enter Fallback Code (e.g. AT-XXXXXX)
              </label>
              <input
                id="redeem-input"
                value={redeemCode}
                onChange={(e) => setRedeemCode(e.target.value)}
                placeholder="AT-XXXXXX or raw token..."
                className={INPUT_CLASSES}
              />
            </div>
            <Button variant="success" onClick={() => redeemMut.mutate()} disabled={!redeemCode || redeemMut.isPending}>
              <CheckCircle2 className="w-4 h-4" aria-hidden="true" />
              Complete Atomic Handover
            </Button>
          </div>

          {qrResult && (
            <div className="p-4 rounded-lg bg-[var(--bg-surface-secondary)] border border-[var(--border)] flex flex-wrap items-center gap-6">
              <div
                className="p-2 bg-white rounded-lg border border-[var(--border)]"
                dangerouslySetInnerHTML={{ __html: qrResult.qr_svg }}
              />
              <div className="space-y-1.5 text-xs">
                <div className="font-semibold text-sm text-[var(--text-primary)]">
                  Single-Use Handover QR (No Sensitive Evidence Embedded)
                </div>
                <div className="text-[var(--text-secondary)]">
                  Fallback Code: <strong className="font-mono text-[var(--text-primary)]">{qrResult.fallback_code}</strong>
                </div>
                <div className="text-[var(--text-muted)]">
                  Expires: {new Date(qrResult.expires_at).toLocaleString()}
                </div>
              </div>
            </div>
          )}
        </SurfaceCard>

        {/* Review Reason Control */}
        <div className="flex flex-wrap items-center gap-3">
          <label htmlFor="claim-review-reason" className="text-xs font-medium text-[var(--text-secondary)]">
            Verification Decision Reason:
          </label>
          <input
            id="claim-review-reason"
            value={reviewReason}
            onChange={(e) => setReviewReason(e.target.value)}
            className={`${INPUT_CLASSES} max-w-md`}
          />
        </div>

        {/* Dynamic Min-Heap Ordered Claims */}
        {isLoading ? (
          <div className="text-sm text-[var(--text-muted)]">Computing Min-Heap priority queue...</div>
        ) : claims.length === 0 ? (
          <SurfaceCard>
            <EmptyState title="No ownership claims in queue" />
          </SurfaceCard>
        ) : (
          <div className="space-y-4">
            {claims.map((c, idx) => (
              <SurfaceCard key={c.id} className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={`#${idx + 1} · P${c.priority_score}`} tone="info" showIcon={false} />
                    <span className="font-mono text-xs font-semibold text-[var(--accent-text)]">
                      {c.asset_tag}
                    </span>
                    <span className="font-semibold text-sm text-[var(--text-primary)]">
                      {c.asset_title}
                    </span>
                    <StatusBadge status={c.asset_criticality} />
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={c.evidence_decision} />
                    <StatusBadge status={c.status} />
                  </div>
                </div>

                <div className="grid sm:grid-cols-3 gap-3 text-xs bg-[var(--bg-surface-secondary)] border border-[var(--border)] p-3 rounded-lg">
                  <div>
                    <span className="text-[var(--text-muted)]">Evidence Confidence: </span>
                    <strong className="text-[var(--text-primary)]">{c.evidence_confidence_score}/100</strong>
                  </div>
                  <div>
                    <span className="text-[var(--text-muted)]">Waiting Duration: </span>
                    <strong className="text-[var(--text-primary)]">{c.waiting_hours}h</strong>
                  </div>
                  <div>
                    <span className="text-[var(--text-muted)]">Asset Status: </span>
                    <strong className="text-[var(--text-primary)]">{c.asset_status}</strong>
                  </div>
                </div>

                {c.evidence?.length > 0 && (
                  <div className="space-y-1 text-xs">
                    <div className="font-medium text-[var(--text-secondary)]">Submitted Ownership Evidence:</div>
                    {c.evidence.map((ev: any) => (
                      <div key={ev.id} className="text-[var(--text-primary)]">
                        • [{ev.evidence_type}] {ev.summary}
                      </div>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap gap-2 pt-1">
                  {c.status !== "APPROVED" && c.asset_status !== "RETURNED" && (
                    <>
                      <Button variant="success" size="sm" onClick={() => reviewMut.mutate({ id: c.id, decision: "APPROVED" })}>
                        Approve Claim
                      </Button>
                      <Button variant="secondary" size="sm" onClick={() => reviewMut.mutate({ id: c.id, decision: "EVIDENCE_REQUIRED" })}>
                        Request Evidence
                      </Button>
                      <Button variant="secondary" size="sm" onClick={() => reviewMut.mutate({ id: c.id, decision: "ESCALATED" })}>
                        Escalate
                      </Button>
                      <Button variant="secondary" size="sm" onClick={() => reviewMut.mutate({ id: c.id, decision: "REJECTED" })}>
                        Reject
                      </Button>
                    </>
                  )}
                  {c.status === "APPROVED" && c.asset_status === "RETURN_AUTHORIZED" && (
                    <Button size="sm" onClick={() => genTokenMut.mutate(c.id)}>
                      <QrCode className="w-3.5 h-3.5" aria-hidden="true" />
                      Generate Handover QR
                    </Button>
                  )}
                </div>
              </SurfaceCard>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
