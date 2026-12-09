"use client";

import { useState } from "react";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ZoomIn, ZoomOut } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  Button,
  PageHeader,
  SELECT_CLASSES,
  SurfaceCard,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

export default function SplitComparePage() {
  const { id } = useParams<{ id: string }>();
  const [leftDocIdx, setLeftDocIdx] = useState(0);
  const [rightDocIdx, setRightDocIdx] = useState(1);
  const [zoom, setZoom] = useState(100);
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);

  const { data: documents = [] } = useQuery({
    queryKey: ["shipment-documents", id],
    queryFn: () => apiFetch<any[]>(`/shipments/${id}/documents`),
  });

  const { data: findingsData } = useQuery({
    queryKey: ["shipment-findings", id],
    queryFn: () => apiFetch<{ items: any[] }>(`/findings?shipment_id=${id}`),
  });

  const leftDoc = documents[leftDocIdx];
  const rightDoc = documents[rightDocIdx] || documents[0];
  const leftVer = leftDoc?.versions?.find((v: any) => v.is_current) || leftDoc?.versions?.[0];
  const rightVer = rightDoc?.versions?.find((v: any) => v.is_current) || rightDoc?.versions?.[0];

  const { data: leftPages = [] } = useQuery({
    queryKey: ["doc-pages", leftVer?.id],
    queryFn: () => apiFetch<any[]>(`/document-versions/${leftVer.id}/pages`),
    enabled: Boolean(leftVer?.id),
  });

  const { data: rightPages = [] } = useQuery({
    queryKey: ["doc-pages", rightVer?.id],
    queryFn: () => apiFetch<any[]>(`/document-versions/${rightVer.id}/pages`),
    enabled: Boolean(rightVer?.id),
  });

  const { data: leftFields = [] } = useQuery({
    queryKey: ["doc-fields", leftVer?.id],
    queryFn: () => apiFetch<any[]>(`/document-versions/${leftVer.id}/fields`),
    enabled: Boolean(leftVer?.id),
  });

  const { data: rightFields = [] } = useQuery({
    queryKey: ["doc-fields", rightVer?.id],
    queryFn: () => apiFetch<any[]>(`/document-versions/${rightVer.id}/fields`),
    enabled: Boolean(rightVer?.id),
  });

  const findings = findingsData?.items || [];
  const activeFinding = findings.find((f) => f.id === selectedFindingId) || findings[0];

  return (
    <AppShell>
      <div className="space-y-4">
        <PageHeader
          title="Cross-Document Split Comparison"
          description="Compare extracted text, normalized values, and evidence side-by-side."
          actions={
            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setZoom((z) => Math.max(75, z - 10))}
                aria-label="Zoom out"
              >
                <ZoomOut className="w-4 h-4" aria-hidden="true" />
              </Button>
              <span className="text-xs font-mono w-12 text-center text-[var(--text-primary)]">
                {zoom}%
              </span>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setZoom((z) => Math.min(150, z + 10))}
                aria-label="Zoom in"
              >
                <ZoomIn className="w-4 h-4" aria-hidden="true" />
              </Button>
            </div>
          }
        />

        {findings.length > 0 && (
          <div className="p-3.5 rounded-xl bg-[var(--status-review-bg)] border border-[var(--status-review-border)] flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-[var(--status-review-text)]">
              Findings ({findings.length}):
            </span>
            {findings.map((f) => {
              const selected = activeFinding?.id === f.id;
              return (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setSelectedFindingId(f.id)}
                  className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                    selected
                      ? "bg-[var(--accent)] text-white"
                      : "bg-[var(--bg-surface)] border border-[var(--border-strong)] text-[var(--text-primary)] hover:bg-[var(--bg-surface-secondary)]"
                  }`}
                >
                  {f.rule_code}: {f.title}
                </button>
              );
            })}
          </div>
        )}

        <div className="grid lg:grid-cols-2 gap-4">
          {[
            {
              id: "left-doc-select",
              label: "Left Document",
              idx: leftDocIdx,
              setIdx: setLeftDocIdx,
              pages: leftPages,
              fields: leftFields,
            },
            {
              id: "right-doc-select",
              label: "Right Document",
              idx: rightDocIdx,
              setIdx: setRightDocIdx,
              pages: rightPages,
              fields: rightFields,
            },
          ].map((pane) => (
            <SurfaceCard key={pane.id} className="p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label
                  htmlFor={pane.id}
                  className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]"
                >
                  {pane.label}
                </label>
                <select
                  id={pane.id}
                  aria-label={pane.label}
                  value={pane.idx}
                  onChange={(e) => pane.setIdx(Number(e.target.value))}
                  className={`${SELECT_CLASSES} py-1.5 text-xs`}
                >
                  {documents.map((d, i) => (
                    <option key={d.id} value={i}>
                      {d.document_type.replace(/_/g, " ")} (v{d.current_version_number})
                    </option>
                  ))}
                </select>
              </div>

              <div
                tabIndex={0}
                role="region"
                aria-label={`${pane.label} extracted text`}
                className="p-3 rounded-lg bg-[var(--bg-surface-secondary)] border border-[var(--border)] max-h-64 overflow-y-auto font-mono whitespace-pre-wrap text-[var(--text-primary)]"
                style={{ fontSize: `${(12 * zoom) / 100}px` }}
              >
                {pane.pages.length > 0
                  ? pane.pages
                      .map(
                        (p: any) =>
                          `--- Page ${p.page_number} (${p.extraction_source}) ---\n${p.raw_text}`
                      )
                      .join("\n\n")
                  : "No extracted text available."}
              </div>

              <div className="space-y-2">
                <div className="text-xs font-semibold text-[var(--text-secondary)]">
                  Normalized Fields
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                  {pane.fields.map((f: any) => (
                    <div
                      key={f.id}
                      className="p-2.5 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)]"
                    >
                      <div className="text-[var(--text-muted)]">{f.field_name}</div>
                      <div className="font-medium text-[var(--text-primary)] truncate mt-0.5">
                        {f.normalized_value || f.raw_value || "—"} {f.unit || ""}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </SurfaceCard>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
