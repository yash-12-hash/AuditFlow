"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/ui/StatusBadge";
import {
  EmptyState,
  INPUT_CLASSES,
  PageHeader,
  SELECT_CLASSES,
  SurfaceCard,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

interface Shipment {
  id: string;
  reference_number: string;
  direction: string;
  exporter_name: string;
  importer_name: string;
  origin_country: string | null;
  destination_country: string | null;
  status: string;
  created_at: string;
}

export default function ShipmentsPage() {
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);

  const { data, isLoading } = useQuery({
    queryKey: ["shipments", search, statusFilter, page],
    queryFn: () => {
      const params = new URLSearchParams({ page: String(page), page_size: "15" });
      if (search) params.set("search", search);
      if (statusFilter) params.set("status", statusFilter);
      return apiFetch<{ items: Shipment[]; total: number; page: number; page_size: number }>(
        `/shipments?${params.toString()}`
      );
    },
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="Shipments"
          description="Manage import/export shipments, upload trade documents, and execute pre-filing checks."
          actions={
            <Link
              href="/shipments/new"
              className="inline-flex items-center justify-center px-4 py-2 rounded-lg bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-[var(--accent-fg)] text-sm font-medium transition-colors"
            >
              + Create Shipment
            </Link>
          }
        />

        <div className="flex flex-wrap gap-3">
          <div className="w-full sm:w-72">
            <label htmlFor="shipment-search" className="sr-only">
              Search shipments
            </label>
            <input
              id="shipment-search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search reference, exporter, importer..."
              className={INPUT_CLASSES}
            />
          </div>
          <div>
            <label htmlFor="shipment-status-filter" className="sr-only">
              Filter shipments by status
            </label>
            <select
              id="shipment-status-filter"
              aria-label="Filter shipments by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className={SELECT_CLASSES}
            >
              <option value="">All statuses</option>
              <option value="draft">Draft</option>
              <option value="documents_uploaded">Documents Uploaded</option>
              <option value="pending_review">Pending Review</option>
              <option value="verified_passed">Verified Passed</option>
              <option value="verified_failed">Verified Failed</option>
              <option value="needs_correction">Needs Correction</option>
              <option value="approved_internal">Approved Internal</option>
            </select>
          </div>
        </div>

        <SurfaceCard padded={false} className="overflow-hidden">
          {isLoading ? (
            <div className="p-8 text-sm text-[var(--text-muted)]">Loading shipments...</div>
          ) : !data || data.items.length === 0 ? (
            <EmptyState
              title="No shipments found"
              description="No shipments match your current search or status filter."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-[var(--bg-surface-secondary)] text-xs font-medium text-[var(--text-secondary)] text-left border-b border-[var(--border)]">
                  <tr>
                    <th className="px-4 py-3">Reference</th>
                    <th className="px-4 py-3">Direction</th>
                    <th className="px-4 py-3">Exporter</th>
                    <th className="px-4 py-3">Importer</th>
                    <th className="px-4 py-3">Route</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {data.items.map((s) => (
                    <tr
                      key={s.id}
                      className="hover:bg-[var(--bg-surface-secondary)]/60 transition-colors"
                    >
                      <td className="px-4 py-3 font-medium">
                        <Link
                          href={`/shipments/${s.id}`}
                          className="text-[var(--accent-text)] hover:underline"
                        >
                          {s.reference_number}
                        </Link>
                      </td>
                      <td className="px-4 py-3 uppercase text-xs text-[var(--text-secondary)]">
                        {s.direction}
                      </td>
                      <td className="px-4 py-3 text-[var(--text-primary)]">{s.exporter_name}</td>
                      <td className="px-4 py-3 text-[var(--text-secondary)]">{s.importer_name}</td>
                      <td className="px-4 py-3 text-xs text-[var(--text-muted)]">
                        {s.origin_country || "—"} → {s.destination_country || "—"}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={s.status} />
                      </td>
                      <td className="px-4 py-3 text-right space-x-3 whitespace-nowrap">
                        <Link
                          href={`/shipments/${s.id}`}
                          className="text-xs font-medium text-[var(--accent-text)] hover:underline"
                        >
                          Open
                        </Link>
                        <Link
                          href={`/shipments/${s.id}/compare`}
                          className="text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:underline"
                        >
                          Compare
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </SurfaceCard>
      </div>
    </AppShell>
  );
}
