"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileUp, Play, SplitSquareHorizontal, Upload } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { AlertBanner, StatusBadge } from "@/components/ui/StatusBadge";
import {
  Button,
  EmptyState,
  INPUT_CLASSES,
  SELECT_CLASSES,
  SectionTitle,
  SurfaceCard,
} from "@/components/ui/Primitives";
import { apiFetch, downloadAuthorizedFile } from "@/lib/api";

interface DocumentVersion {
  id: string;
  version_number: number;
  original_filename: string;
  extraction_status: string;
  extraction_method: string | null;
  extraction_error: string | null;
  page_count: number;
  is_current: boolean;
  correction_note: string | null;
}

interface DocumentItem {
  id: string;
  document_type: string;
  predicted_type: string | null;
  classification_confidence: number | null;
  classification_uncertainty: string | null;
  classification_evidence: string | null;
  current_version_number: number;
  processing_status: string;
  versions: DocumentVersion[];
}

interface ExtractedField {
  id: string;
  field_name: string;
  raw_value: string | null;
  normalized_value: string | null;
  unit: string | null;
  source_page: number | null;
  supporting_text: string | null;
  extraction_method: string;
  confidence: number | null;
  review_status: string;
  evidence_verified: boolean;
}

const DOC_TYPES = [
  { value: "unknown", label: "Auto-detect" },
  { value: "commercial_invoice", label: "Commercial Invoice" },
  { value: "packing_list", label: "Packing List" },
  { value: "bill_of_lading", label: "Bill of Lading" },
  { value: "certificate_of_origin", label: "Certificate of Origin" },
  { value: "air_waybill", label: "Air Waybill" },
  { value: "insurance_certificate", label: "Insurance Certificate" },
  { value: "shipping_bill", label: "Shipping Bill" },
  { value: "bill_of_entry", label: "Bill of Entry" },
  { value: "purchase_order", label: "Purchase Order" },
  { value: "other_certificate", label: "Other Certificate" },
];

export default function ShipmentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const [selectedDocType, setSelectedDocType] = useState("unknown");
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [selectedVersionId, setSelectedVersionId] = useState<string | null>(null);
  const [correctingDocId, setCorrectingDocId] = useState<string | null>(null);
  const [correctionNote, setCorrectionNote] = useState("Corrected discrepancy");

  const { data: shipment } = useQuery({
    queryKey: ["shipment", id],
    queryFn: () => apiFetch<any>(`/shipments/${id}`),
  });

  const { data: documents = [] } = useQuery({
    queryKey: ["shipment-documents", id],
    queryFn: () => apiFetch<DocumentItem[]>(`/shipments/${id}/documents`),
  });

  const { data: runs = [] } = useQuery({
    queryKey: ["shipment-runs", id],
    queryFn: () => apiFetch<any[]>(`/shipments/${id}/verification-runs`),
  });

  const { data: findingsData } = useQuery({
    queryKey: ["shipment-findings", id],
    queryFn: () => apiFetch<{ items: any[] }>(`/findings?shipment_id=${id}`),
  });

  const { data: fields = [] } = useQuery({
    queryKey: ["version-fields", selectedVersionId],
    queryFn: () => apiFetch<ExtractedField[]>(`/document-versions/${selectedVersionId}/fields`),
    enabled: Boolean(selectedVersionId),
  });

  const verifyMut = useMutation({
    mutationFn: () => apiFetch<any>(`/shipments/${id}/verify`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["shipment", id] });
      qc.invalidateQueries({ queryKey: ["shipment-runs", id] });
      qc.invalidateQueries({ queryKey: ["shipment-findings", id] });
    },
  });

  const handleFileUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setUploadError(null);
    for (const file of Array.from(files)) {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("document_type", selectedDocType);
      try {
        await apiFetch(`/shipments/${id}/documents?sync_process=true`, {
          method: "POST",
          body: fd,
        });
      } catch (err: any) {
        setUploadError(err?.message || `Failed uploading ${file.name}`);
      }
    }
    qc.invalidateQueries({ queryKey: ["shipment-documents", id] });
    qc.invalidateQueries({ queryKey: ["shipment", id] });
  };

  const handleCorrectedUpload = async (docId: string, file: File | null) => {
    if (!file) return;
    setUploadError(null);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("correction_note", correctionNote);
    try {
      await apiFetch(`/documents/${docId}/versions?reverify=true`, {
        method: "POST",
        body: fd,
      });
      setCorrectingDocId(null);
      qc.invalidateQueries({ queryKey: ["shipment-documents", id] });
      qc.invalidateQueries({ queryKey: ["shipment-runs", id] });
      qc.invalidateQueries({ queryKey: ["shipment-findings", id] });
      qc.invalidateQueries({ queryKey: ["shipment", id] });
    } catch (err: any) {
      setUploadError(err?.message || "Failed uploading corrected version");
    }
  };

  const handleReportDownload = async (format: "pdf" | "csv" | "json") => {
    const rep = await apiFetch<{ download_url: string; id: string }>(
      `/shipments/${id}/reports?format=${format}`,
      { method: "POST" }
    );
    await downloadAuthorizedFile(
      `/reports/${rep.id}/download`,
      `auditflow-${id.slice(0, 8)}.${format}`
    );
  };

  const latestRun = runs[0];
  const findings = findingsData?.items || [];

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
                {shipment ? shipment.reference_number : "Loading..."}
              </h1>
              {shipment && <StatusBadge status={shipment.status} />}
            </div>
            {shipment && (
              <p className="text-sm text-[var(--text-muted)]">
                {shipment.exporter_name} → {shipment.importer_name} ({shipment.origin_country || "?"}{" "}
                to {shipment.destination_country || "?"})
              </p>
            )}
          </div>

          <div className="flex flex-wrap gap-2">
            <Link
              href={`/shipments/${id}/compare`}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] hover:bg-[var(--bg-surface-secondary)] text-sm font-medium text-[var(--text-primary)] transition-colors"
            >
              <SplitSquareHorizontal className="w-4 h-4" aria-hidden="true" />
              Split Compare
            </Link>
            <Button
              onClick={() => verifyMut.mutate()}
              disabled={verifyMut.isPending || documents.length === 0}
            >
              <Play className="w-4 h-4" aria-hidden="true" />
              {verifyMut.isPending ? "Running Rules..." : "Run Verification"}
            </Button>
            <Button variant="secondary" onClick={() => handleReportDownload("pdf")}>
              <Download className="w-4 h-4" aria-hidden="true" /> PDF
            </Button>
            <Button variant="secondary" onClick={() => handleReportDownload("csv")}>
              <Download className="w-4 h-4" aria-hidden="true" /> CSV
            </Button>
            <Button variant="secondary" onClick={() => handleReportDownload("json")}>
              <Download className="w-4 h-4" aria-hidden="true" /> JSON
            </Button>
          </div>
        </div>

        {/* Document Upload Dropzone */}
        <div
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            handleFileUpload(e.dataTransfer.files);
          }}
          className="p-6 rounded-xl border-2 border-dashed border-[var(--border-strong)] bg-[var(--bg-surface)] flex flex-wrap items-center justify-between gap-4"
        >
          <div className="flex items-center gap-3">
            <FileUp className="w-7 h-7 text-[var(--accent-text)] shrink-0" aria-hidden="true" />
            <div>
              <div className="font-medium text-sm text-[var(--text-primary)]">
                Upload Trade Documents (PDF, PNG, JPEG, TIFF)
              </div>
              <div className="text-xs text-[var(--text-muted)]">
                Drag and drop files here or choose files. SHA-256 deduplication and OCR run
                automatically.
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div>
              <label htmlFor="upload-doc-type" className="sr-only">
                Document type
              </label>
              <select
                id="upload-doc-type"
                aria-label="Document type"
                value={selectedDocType}
                onChange={(e) => setSelectedDocType(e.target.value)}
                className={SELECT_CLASSES}
              >
                {DOC_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </select>
            </div>
            <label className="cursor-pointer inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[var(--brand-primary)] hover:opacity-90 text-white text-sm font-medium transition-opacity">
              <Upload className="w-4 h-4" aria-hidden="true" />
              <span>Select Files</span>
              <input
                type="file"
                multiple
                aria-label="Select trade documents to upload"
                accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff"
                className="sr-only"
                onChange={(e) => handleFileUpload(e.target.files)}
              />
            </label>
          </div>
        </div>

        {uploadError && <AlertBanner tone="fail">{uploadError}</AlertBanner>}

        {/* Documents & Versions */}
        <SurfaceCard>
          <SectionTitle>Uploaded Documents ({documents.length})</SectionTitle>
          {documents.length === 0 ? (
            <EmptyState title="No documents uploaded yet" />
          ) : (
            <div className="space-y-3">
              {documents.map((d) => {
                const curr =
                  d.versions.find((v) => v.is_current) || d.versions[d.versions.length - 1];
                return (
                  <div
                    key={d.id}
                    className="p-4 rounded-lg border border-[var(--border)] bg-[var(--bg-surface-secondary)]/40 flex flex-wrap items-center justify-between gap-4"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-sm text-[var(--text-primary)] capitalize">
                          {d.document_type.replace(/_/g, " ")}
                        </span>
                        <StatusBadge status={`v${d.current_version_number}`} tone="neutral" showIcon={false} />
                        <StatusBadge status={d.processing_status} />
                      </div>
                      {curr && (
                        <div className="text-xs text-[var(--text-secondary)]">
                          {curr.original_filename} · {curr.page_count} page(s) ·{" "}
                          {curr.extraction_method || "pending"}
                        </div>
                      )}
                      {d.classification_evidence && (
                        <div className="text-xs text-[var(--text-muted)]">
                          {d.classification_evidence}
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {curr && (
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => setSelectedVersionId(curr.id)}
                        >
                          Inspect Fields
                        </Button>
                      )}
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() =>
                          setCorrectingDocId(correctingDocId === d.id ? null : d.id)
                        }
                      >
                        Upload Correction
                      </Button>
                    </div>

                    {correctingDocId === d.id && (
                      <div className="w-full pt-3 border-t border-[var(--border)] flex flex-wrap items-center gap-3">
                        <input
                          value={correctionNote}
                          onChange={(e) => setCorrectionNote(e.target.value)}
                          aria-label="Reason for correction"
                          placeholder="Reason for correction..."
                          className={`${INPUT_CLASSES} flex-1 min-w-[200px]`}
                        />
                        <input
                          type="file"
                          aria-label="Upload corrected document file"
                          accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff"
                          onChange={(e) =>
                            handleCorrectedUpload(d.id, e.target.files?.[0] || null)
                          }
                          className="text-xs text-[var(--text-secondary)]"
                        />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </SurfaceCard>

        {/* Extracted Fields Inspector */}
        {selectedVersionId && (
          <SurfaceCard>
            <SectionTitle
              right={
                <Button variant="ghost" size="sm" onClick={() => setSelectedVersionId(null)}>
                  Close
                </Button>
              }
            >
              Extracted Fields (Version {selectedVersionId.slice(0, 8)})
            </SectionTitle>
            {fields.length === 0 ? (
              <EmptyState title="No structured fields extracted for this version" />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border)] text-left text-[var(--text-muted)]">
                      <th className="py-2 pr-3">Field</th>
                      <th className="py-2 pr-3">Raw Value</th>
                      <th className="py-2 pr-3">Normalized</th>
                      <th className="py-2 pr-3">Page</th>
                      <th className="py-2 pr-3">Method</th>
                      <th className="py-2">Evidence Snippet</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {fields.map((f) => (
                      <tr key={f.id}>
                        <td className="py-2 pr-3 font-medium text-[var(--text-primary)]">
                          {f.field_name}
                        </td>
                        <td className="py-2 pr-3 text-[var(--text-secondary)]">
                          {f.raw_value || "—"}
                        </td>
                        <td className="py-2 pr-3 font-mono text-[var(--text-primary)]">
                          {f.normalized_value || "—"} {f.unit || ""}
                        </td>
                        <td className="py-2 pr-3 text-[var(--text-secondary)]">
                          {f.source_page ?? "—"}
                        </td>
                        <td className="py-2 pr-3 text-[var(--text-muted)]">
                          {f.extraction_method}
                        </td>
                        <td className="py-2 text-[var(--text-muted)] max-w-xs truncate">
                          {f.supporting_text || "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </SurfaceCard>
        )}

        {/* Latest Verification Run & Findings */}
        {latestRun && (
          <div className="grid lg:grid-cols-2 gap-6">
            <SurfaceCard>
              <SectionTitle
                right={
                  <div className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                    <StatusBadge status={latestRun.overall_result} />
                    <span>Score: {latestRun.internal_review_score ?? "N/A"}/100</span>
                  </div>
                }
              >
                Rule Results (Run #{latestRun.run_number})
              </SectionTitle>
              <div className="space-y-2.5">
                {latestRun.rule_results.map((rr: any) => (
                  <div
                    key={rr.rule_code}
                    className="p-3 rounded-lg border border-[var(--border)] flex items-start justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="text-sm font-medium text-[var(--text-primary)]">
                        {rr.rule_code}: {rr.rule_name}
                      </div>
                      <div className="text-xs text-[var(--text-muted)] mt-0.5">
                        {rr.explanation}
                      </div>
                    </div>
                    <StatusBadge status={rr.status} />
                  </div>
                ))}
              </div>
            </SurfaceCard>

            <SurfaceCard>
              <SectionTitle>Discrepancy Findings ({findings.length})</SectionTitle>
              {findings.length === 0 ? (
                <EmptyState title="No discrepancy findings recorded" />
              ) : (
                <div className="space-y-3">
                  {findings.map((f: any) => (
                    <div
                      key={f.id}
                      className="p-3.5 rounded-lg border border-[var(--border)] space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <StatusBadge
                          status={f.severity}
                          label={`${f.rule_code} · ${f.severity.toUpperCase()}`}
                        />
                        <StatusBadge status={f.status} />
                      </div>
                      <div className="font-medium text-sm text-[var(--text-primary)]">
                        {f.title}
                      </div>
                      <div className="text-xs text-[var(--text-secondary)]">{f.explanation}</div>
                      {(f.absolute_difference || f.relative_difference) && (
                        <div className="text-xs font-mono text-[var(--text-muted)]">
                          Diff: {f.absolute_difference} ({f.relative_difference || "—"})
                        </div>
                      )}
                      <div className="text-xs text-[var(--accent-text)]">{f.suggested_action}</div>
                    </div>
                  ))}
                </div>
              )}
            </SurfaceCard>
          </div>
        )}
      </div>
    </AppShell>
  );
}
