"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Plus, Search, Sparkles } from "lucide-react";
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

export default function AssetTraceHubPage() {
  const qc = useQueryClient();
  const [searchQ, setSearchQ] = useState("");
  const [prefixQ, setPrefixQ] = useState("");
  const [showLostForm, setShowLostForm] = useState(false);
  const [showFoundForm, setShowFoundForm] = useState(false);
  const [msg, setMsg] = useState<{ tone: "info" | "fail"; text: string } | null>(null);

  // Lost Report Form
  const [lCat, setLCat] = useState("electronics");
  const [lBrand, setLBrand] = useState("");
  const [lModel, setLModel] = useState("");
  const [lColor, setLColor] = useState("");
  const [lTitle, setLTitle] = useState("");
  const [lDesc, setLDesc] = useState("");
  const [lLoc, setLLoc] = useState("");
  const [lFeatures, setLFeatures] = useState("");

  // Found Asset Form
  const [fTag, setFTag] = useState("");
  const [fCat, setFCat] = useState("electronics");
  const [fBrand, setFBrand] = useState("");
  const [fModel, setFModel] = useState("");
  const [fColor, setFColor] = useState("");
  const [fTitle, setFTitle] = useState("");
  const [fDesc, setFDesc] = useState("");
  const [fLoc, setFLoc] = useState("");
  const [fCrit, setFCrit] = useState("high");
  const [fSerial, setFSerial] = useState("");

  const { data: locations = [] } = useQuery({
    queryKey: ["at-locations"],
    queryFn: () => apiFetch<any[]>("/assettrace/locations"),
  });

  const { data: foundRes } = useQuery({
    queryKey: ["at-found", searchQ, prefixQ],
    queryFn: () => {
      const p = new URLSearchParams();
      if (searchQ) p.set("q", searchQ);
      if (prefixQ) p.set("prefix", prefixQ);
      return apiFetch<{ items: any[]; dsa_stats: any }>(`/assettrace/found-assets?${p.toString()}`);
    },
  });

  const { data: lostReports = [] } = useQuery({
    queryKey: ["at-lost"],
    queryFn: () => apiFetch<any[]>("/assettrace/lost-reports"),
  });

  const { data: notifications = [] } = useQuery({
    queryKey: ["at-notifications"],
    queryFn: () => apiFetch<any[]>("/assettrace/notifications"),
  });

  const createLostMut = useMutation({
    mutationFn: () =>
      apiFetch("/assettrace/lost-reports", {
        method: "POST",
        body: JSON.stringify({
          category: lCat,
          brand: lBrand || null,
          model: lModel || null,
          color: lColor || null,
          title: lTitle,
          description: lDesc,
          last_known_location_id: lLoc || null,
          distinguishing_features: lFeatures || null,
        }),
      }),
    onSuccess: () => {
      setShowLostForm(false);
      setLTitle("");
      setLDesc("");
      setMsg({ tone: "info", text: "Lost report submitted. Run Multimodal Match to check found inventory." });
      qc.invalidateQueries({ queryKey: ["at-lost"] });
    },
    onError: (e: any) => setMsg({ tone: "fail", text: e?.message || "Failed to submit lost report" }),
  });

  const createFoundMut = useMutation({
    mutationFn: () =>
      apiFetch("/assettrace/found-assets", {
        method: "POST",
        body: JSON.stringify({
          asset_tag: fTag,
          category: fCat,
          brand: fBrand || null,
          model: fModel || null,
          color: fColor || null,
          title: fTitle,
          description: fDesc,
          found_location_id: fLoc || null,
          current_location_id: fLoc || null,
          criticality: fCrit,
          serial_number: fSerial || null,
        }),
      }),
    onSuccess: () => {
      setShowFoundForm(false);
      setFTag("");
      setFTitle("");
      setFDesc("");
      setFSerial("");
      setMsg({ tone: "info", text: "Found asset registered with SHA-256 custody genesis event." });
      qc.invalidateQueries({ queryKey: ["at-found"] });
    },
    onError: (e: any) => setMsg({ tone: "fail", text: e?.message || "Failed to register found asset" }),
  });

  const markReadMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/assettrace/notifications/${id}/read`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["at-notifications"] }),
  });

  const foundAssets = foundRes?.items || [];
  const dsaStats = foundRes?.dsa_stats;
  const unreadNotifs = notifications.filter((n) => !n.is_read);

  return (
    <AppShell>
      <div className="space-y-6">
        <PageHeader
          title="AssetTrace 2.0 — Lost & Found Hub"
          description="Identify. Verify. Recover. Trace. Prevent. Separate lost reporting, found custody, and protected evidence."
          actions={
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" onClick={() => setShowLostForm((v) => !v)}>
                <Plus className="w-4 h-4" aria-hidden="true" />
                Report Lost Item
              </Button>
              <Button onClick={() => setShowFoundForm((v) => !v)}>
                <Plus className="w-4 h-4" aria-hidden="true" />
                Register Found Asset
              </Button>
              <Link
                href="/assettrace/matching"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] hover:bg-[var(--bg-surface-secondary)] text-sm font-medium text-[var(--text-primary)] transition-colors"
              >
                <Sparkles className="w-4 h-4 text-[var(--accent-text)]" aria-hidden="true" />
                Run Matching
              </Link>
            </div>
          }
        />

        {msg && <AlertBanner tone={msg.tone}>{msg.text}</AlertBanner>}

        {/* Quick KPI Row */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <SurfaceCard className="p-4">
            <div className="text-xs text-[var(--text-muted)]">Found Assets Indexed</div>
            <div className="text-2xl font-semibold text-[var(--text-primary)] mt-1">
              {foundAssets.length}
            </div>
          </SurfaceCard>
          <SurfaceCard className="p-4">
            <div className="text-xs text-[var(--text-muted)]">Active Lost Reports</div>
            <div className="text-2xl font-semibold text-[var(--text-primary)] mt-1">
              {lostReports.length}
            </div>
          </SurfaceCard>
          <SurfaceCard className="p-4">
            <div className="text-xs text-[var(--text-muted)]">HashMap Load Factor</div>
            <div className="text-2xl font-semibold text-[var(--text-primary)] mt-1 tabular-nums">
              {dsaStats?.hashmap?.load_factor ?? "0.0"}
            </div>
          </SurfaceCard>
          <SurfaceCard className="p-4">
            <div className="text-xs text-[var(--text-muted)]">Unread Notifications</div>
            <div className="text-2xl font-semibold text-[var(--text-primary)] mt-1">
              {unreadNotifs.length}
            </div>
          </SurfaceCard>
        </div>

        {/* Report Lost Item Form */}
        {showLostForm && (
          <SurfaceCard className="space-y-4">
            <SectionTitle>Submit Lost Item Report</SectionTitle>
            <div className="grid sm:grid-cols-3 gap-3">
              <div>
                <label htmlFor="lost-cat" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Category
                </label>
                <select id="lost-cat" value={lCat} onChange={(e) => setLCat(e.target.value)} className={`${SELECT_CLASSES} w-full`}>
                  <option value="electronics">Electronics</option>
                  <option value="bag">Bag / Backpack</option>
                  <option value="identity_document">Identity Document</option>
                  <option value="clothing">Clothing</option>
                  <option value="accessories">Accessories</option>
                </select>
              </div>
              <div>
                <label htmlFor="lost-brand" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Brand
                </label>
                <input id="lost-brand" value={lBrand} onChange={(e) => setLBrand(e.target.value)} placeholder="Dell / Apple" className={INPUT_CLASSES} />
              </div>
              <div>
                <label htmlFor="lost-model" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Model
                </label>
                <input id="lost-model" value={lModel} onChange={(e) => setLModel(e.target.value)} placeholder="XPS 13" className={INPUT_CLASSES} />
              </div>
              <div>
                <label htmlFor="lost-color" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Color
                </label>
                <input id="lost-color" value={lColor} onChange={(e) => setLColor(e.target.value)} placeholder="Black" className={INPUT_CLASSES} />
              </div>
              <div>
                <label htmlFor="lost-loc" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Last Known Location
                </label>
                <select id="lost-loc" value={lLoc} onChange={(e) => setLLoc(e.target.value)} className={`${SELECT_CLASSES} w-full`}>
                  <option value="">Uncertain / Unknown</option>
                  {locations.map((loc) => (
                    <option key={loc.id} value={loc.id}>{loc.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="lost-title" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Report Title
                </label>
                <input id="lost-title" value={lTitle} onChange={(e) => setLTitle(e.target.value)} placeholder="Black laptop left in library" className={INPUT_CLASSES} />
              </div>
            </div>
            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor="lost-desc" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Description
                </label>
                <textarea id="lost-desc" rows={2} value={lDesc} onChange={(e) => setLDesc(e.target.value)} placeholder="General appearance and context..." className={INPUT_CLASSES} />
              </div>
              <div>
                <label htmlFor="lost-feat" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Distinguishing Features
                </label>
                <textarea id="lost-feat" rows={2} value={lFeatures} onChange={(e) => setLFeatures(e.target.value)} placeholder="Stickers, scratches, engraving..." className={INPUT_CLASSES} />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setShowLostForm(false)}>Cancel</Button>
              <Button onClick={() => createLostMut.mutate()} disabled={createLostMut.isPending}>
                Submit Lost Report
              </Button>
            </div>
          </SurfaceCard>
        )}

        {/* Register Found Asset Form */}
        {showFoundForm && (
          <SurfaceCard className="space-y-4">
            <SectionTitle>Register Found Asset (Custody Intake)</SectionTitle>
            <div className="grid sm:grid-cols-4 gap-3">
              <div>
                <label htmlFor="f-tag" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Asset Tag
                </label>
                <input id="f-tag" value={fTag} onChange={(e) => setFTag(e.target.value)} placeholder="AST-2026-099" className={INPUT_CLASSES} />
              </div>
              <div>
                <label htmlFor="f-cat" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Category
                </label>
                <select id="f-cat" value={fCat} onChange={(e) => setFCat(e.target.value)} className={`${SELECT_CLASSES} w-full`}>
                  <option value="electronics">Electronics</option>
                  <option value="bag">Bag / Backpack</option>
                  <option value="identity_document">Identity Document</option>
                  <option value="clothing">Clothing</option>
                  <option value="accessories">Accessories</option>
                </select>
              </div>
              <div>
                <label htmlFor="f-crit" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Criticality
                </label>
                <select id="f-crit" value={fCrit} onChange={(e) => setFCrit(e.target.value)} className={`${SELECT_CLASSES} w-full`}>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="critical">Critical</option>
                </select>
              </div>
              <div>
                <label htmlFor="f-loc" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Custody Location
                </label>
                <select id="f-loc" value={fLoc} onChange={(e) => setFLoc(e.target.value)} className={`${SELECT_CLASSES} w-full`}>
                  <option value="">Select location</option>
                  {locations.map((loc) => (
                    <option key={loc.id} value={loc.id}>{loc.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="f-brand" className="block text-xs font-medium text-[var(--text-primary)] mb-1">Brand</label>
                <input id="f-brand" value={fBrand} onChange={(e) => setFBrand(e.target.value)} placeholder="Dell" className={INPUT_CLASSES} />
              </div>
              <div>
                <label htmlFor="f-model" className="block text-xs font-medium text-[var(--text-primary)] mb-1">Model</label>
                <input id="f-model" value={fModel} onChange={(e) => setFModel(e.target.value)} placeholder="XPS 13" className={INPUT_CLASSES} />
              </div>
              <div>
                <label htmlFor="f-color" className="block text-xs font-medium text-[var(--text-primary)] mb-1">Color</label>
                <input id="f-color" value={fColor} onChange={(e) => setFColor(e.target.value)} placeholder="Black" className={INPUT_CLASSES} />
              </div>
              <div>
                <label htmlFor="f-serial" className="block text-xs font-medium text-[var(--text-primary)] mb-1">
                  Protected Serial (Staff Only)
                </label>
                <input id="f-serial" value={fSerial} onChange={(e) => setFSerial(e.target.value)} placeholder="SN-XXXX-99" className={INPUT_CLASSES} />
              </div>
            </div>
            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor="f-title" className="block text-xs font-medium text-[var(--text-primary)] mb-1">Title</label>
                <input id="f-title" value={fTitle} onChange={(e) => setFTitle(e.target.value)} placeholder="Black Dell XPS 13 Laptop" className={INPUT_CLASSES} />
              </div>
              <div>
                <label htmlFor="f-desc" className="block text-xs font-medium text-[var(--text-primary)] mb-1">Description</label>
                <input id="f-desc" value={fDesc} onChange={(e) => setFDesc(e.target.value)} placeholder="Found at reading table..." className={INPUT_CLASSES} />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setShowFoundForm(false)}>Cancel</Button>
              <Button onClick={() => createFoundMut.mutate()} disabled={createFoundMut.isPending}>
                Register Asset
              </Button>
            </div>
          </SurfaceCard>
        )}

        {/* DSA Search Bar (BM25 + Prefix Trie + HashMap) */}
        <div className="grid sm:grid-cols-2 gap-3">
          <div className="relative">
            <label htmlFor="at-bm25-search" className="sr-only">BM25 / HashMap keyword search</label>
            <Search className="w-4 h-4 text-[var(--text-muted)] absolute left-3 top-2.5" aria-hidden="true" />
            <input
              id="at-bm25-search"
              value={searchQ}
              onChange={(e) => setSearchQ(e.target.value)}
              placeholder="BM25 / HashMap search (e.g. AST-LAP-001 or black notebook)..."
              className={`${INPUT_CLASSES} pl-9`}
            />
          </div>
          <div>
            <label htmlFor="at-trie-prefix" className="sr-only">Prefix Trie filter</label>
            <input
              id="at-trie-prefix"
              value={prefixQ}
              onChange={(e) => setPrefixQ(e.target.value)}
              placeholder="Trie prefix autocomplete (e.g. AST- or Dell)..."
              className={INPUT_CLASSES}
            />
          </div>
        </div>

        <div className="grid lg:grid-cols-3 gap-6">
          <SurfaceCard className="lg:col-span-2" padded={false}>
            <div className="p-5 pb-3">
              <SectionTitle>Found Assets Inventory ({foundAssets.length})</SectionTitle>
            </div>
            {foundAssets.length === 0 ? (
              <EmptyState title="No found assets match your query" />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="bg-[var(--bg-surface-secondary)] text-[var(--text-secondary)] text-left border-y border-[var(--border)]">
                    <tr>
                      <th className="px-4 py-2.5">Asset Tag</th>
                      <th className="px-4 py-2.5">Item</th>
                      <th className="px-4 py-2.5">Category</th>
                      <th className="px-4 py-2.5">Criticality</th>
                      <th className="px-4 py-2.5">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {foundAssets.map((a) => (
                      <tr key={a.id} className="hover:bg-[var(--bg-surface-secondary)]/50">
                        <td className="px-4 py-2.5 font-mono font-medium text-[var(--accent-text)]">
                          <Link href={`/assettrace/custody?asset=${a.id}`} className="hover:underline">
                            {a.asset_tag}
                          </Link>
                        </td>
                        <td className="px-4 py-2.5">
                          <div className="font-medium text-[var(--text-primary)]">{a.title}</div>
                          <div className="text-[var(--text-muted)] truncate max-w-xs">{a.description}</div>
                        </td>
                        <td className="px-4 py-2.5 text-[var(--text-secondary)]">{a.category}</td>
                        <td className="px-4 py-2.5"><StatusBadge status={a.criticality} /></td>
                        <td className="px-4 py-2.5"><StatusBadge status={a.status} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </SurfaceCard>

          <div className="space-y-6">
            <SurfaceCard>
              <SectionTitle>Recent Lost Reports ({lostReports.length})</SectionTitle>
              {lostReports.length === 0 ? (
                <EmptyState title="No lost reports submitted" />
              ) : (
                <ul className="space-y-3 text-xs">
                  {lostReports.slice(0, 6).map((r) => (
                    <li key={r.id} className="pb-2.5 border-b border-[var(--border)] last:border-0 last:pb-0 space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-medium text-[var(--text-primary)]">{r.report_code}</span>
                        <StatusBadge status={r.status} />
                      </div>
                      <div className="text-[var(--text-secondary)]">{r.title}</div>
                    </li>
                  ))}
                </ul>
              )}
            </SurfaceCard>

            <SurfaceCard>
              <SectionTitle
                right={<Bell className="w-4 h-4 text-[var(--text-muted)]" aria-hidden="true" />}
              >
                Recovery Notifications
              </SectionTitle>
              {notifications.length === 0 ? (
                <EmptyState title="No notifications yet" />
              ) : (
                <ul className="space-y-2.5 text-xs">
                  {notifications.slice(0, 5).map((n) => (
                    <li key={n.id} className="p-2.5 rounded-lg bg-[var(--bg-surface-secondary)] border border-[var(--border)] space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-[var(--text-primary)]">{n.title}</span>
                        {!n.is_read && (
                          <button
                            type="button"
                            onClick={() => markReadMut.mutate(n.id)}
                            className="text-[11px] text-[var(--accent-text)] hover:underline cursor-pointer"
                          >
                            Mark read
                          </button>
                        )}
                      </div>
                      <p className="text-[var(--text-secondary)]">{n.message}</p>
                    </li>
                  ))}
                </ul>
              )}
            </SurfaceCard>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
