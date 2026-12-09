"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import { AlertBanner, StatusBadge } from "@/components/ui/StatusBadge";
import {
  Button,
  INPUT_CLASSES,
  PageHeader,
  SELECT_CLASSES,
  SectionTitle,
  SurfaceCard,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function SettingsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [aiAuthorized, setAiAuthorized] = useState(false);
  const [aiProvider, setAiProvider] = useState("none");
  const [qtyTol, setQtyTol] = useState(0);
  const [wtTol, setWtTol] = useState(2);

  const [newEmail, setNewEmail] = useState("");
  const [newName, setNewName] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState("trade_operator");
  const [msg, setMsg] = useState<{ tone: "info" | "fail"; text: string } | null>(null);

  const { data: settings } = useQuery({
    queryKey: ["org-settings"],
    queryFn: () => apiFetch<any>("/organization/settings"),
  });

  const { data: members = [] } = useQuery({
    queryKey: ["org-members"],
    queryFn: () => apiFetch<any[]>("/organization/members"),
    enabled: user?.role === "org_admin" || user?.role === "compliance_reviewer",
  });

  useEffect(() => {
    if (settings) {
      setAiAuthorized(settings.ai_processing_authorized);
      setAiProvider(settings.ai_provider);
      setQtyTol(settings.quantity_tolerance_pct);
      setWtTol(settings.weight_tolerance_pct);
    }
  }, [settings]);

  const saveSettings = useMutation({
    mutationFn: () =>
      apiFetch("/organization/settings", {
        method: "PATCH",
        body: JSON.stringify({
          ai_processing_authorized: aiAuthorized,
          ai_provider: aiProvider,
          quantity_tolerance_pct: Number(qtyTol),
          weight_tolerance_pct: Number(wtTol),
        }),
      }),
    onSuccess: () => {
      setMsg({ tone: "info", text: "Organization settings saved." });
      qc.invalidateQueries({ queryKey: ["org-settings"] });
    },
    onError: (e: any) => setMsg({ tone: "fail", text: e?.message || "Failed to save settings" }),
  });

  const addMember = useMutation({
    mutationFn: () =>
      apiFetch("/organization/members", {
        method: "POST",
        body: JSON.stringify({
          email: newEmail,
          full_name: newName,
          password: newPassword,
          role: newRole,
        }),
      }),
    onSuccess: () => {
      setNewEmail("");
      setNewName("");
      setNewPassword("");
      setMsg({ tone: "info", text: "Member added to organization." });
      qc.invalidateQueries({ queryKey: ["org-members"] });
    },
    onError: (e: any) => setMsg({ tone: "fail", text: e?.message || "Failed to add member" }),
  });

  return (
    <AppShell>
      <div className="max-w-4xl space-y-6">
        <PageHeader
          title="Organization & User Management"
          description="Configure verification tolerances, AI provider authorization, and organization members."
        />

        {msg && <AlertBanner tone={msg.tone}>{msg.text}</AlertBanner>}

        <SurfaceCard className="space-y-4">
          <SectionTitle>Verification &amp; AI Policy</SectionTitle>
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="ai-provider-select" className="block text-xs font-medium text-[var(--text-primary)] mb-1.5">
                AI Provider
              </label>
              <select
                id="ai-provider-select"
                value={aiProvider}
                onChange={(e) => setAiProvider(e.target.value)}
                className={`${SELECT_CLASSES} w-full`}
              >
                <option value="none">None (Deterministic Local Only)</option>
                <option value="gemini">Google Gemini (Requires API Key)</option>
                <option value="ollama">Local Ollama</option>
              </select>
            </div>
            <div className="flex items-center gap-2.5 pt-5">
              <input
                id="aiAuth"
                type="checkbox"
                checked={aiAuthorized}
                onChange={(e) => setAiAuthorized(e.target.checked)}
                className="w-4 h-4 accent-[var(--accent)]"
              />
              <label htmlFor="aiAuth" className="text-sm text-[var(--text-primary)]">
                Authorize sending document excerpts to configured AI provider
              </label>
            </div>
            <div>
              <label htmlFor="qty-tol-input" className="block text-xs font-medium text-[var(--text-primary)] mb-1.5">
                Quantity Tolerance (%)
              </label>
              <input
                id="qty-tol-input"
                type="number"
                step="0.1"
                value={qtyTol}
                onChange={(e) => setQtyTol(Number(e.target.value))}
                className={INPUT_CLASSES}
              />
            </div>
            <div>
              <label htmlFor="wt-tol-input" className="block text-xs font-medium text-[var(--text-primary)] mb-1.5">
                Weight Tolerance (%)
              </label>
              <input
                id="wt-tol-input"
                type="number"
                step="0.1"
                value={wtTol}
                onChange={(e) => setWtTol(Number(e.target.value))}
                className={INPUT_CLASSES}
              />
            </div>
          </div>
          <Button onClick={() => saveSettings.mutate()}>Save Policy Settings</Button>
        </SurfaceCard>

        <SurfaceCard className="space-y-4">
          <SectionTitle>Organization Members ({members.length})</SectionTitle>
          {user?.role === "org_admin" && (
            <div className="grid sm:grid-cols-5 gap-2">
              <input
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                aria-label="New member full name"
                placeholder="Full name"
                className={`${INPUT_CLASSES} text-xs`}
              />
              <input
                value={newEmail}
                onChange={(e) => setNewEmail(e.target.value)}
                aria-label="New member email"
                placeholder="Email"
                className={`${INPUT_CLASSES} text-xs`}
              />
              <input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                aria-label="New member password"
                placeholder="Password"
                className={`${INPUT_CLASSES} text-xs`}
              />
              <select
                value={newRole}
                aria-label="New member role"
                onChange={(e) => setNewRole(e.target.value)}
                className={`${SELECT_CLASSES} text-xs`}
              >
                <option value="trade_operator">Trade Operator</option>
                <option value="compliance_reviewer">Compliance Reviewer</option>
                <option value="auditor">Auditor</option>
                <option value="org_admin">Org Admin</option>
              </select>
              <Button variant="secondary" size="sm" onClick={() => addMember.mutate()}>
                Add Member
              </Button>
            </div>
          )}

          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--border)] text-left text-[var(--text-muted)]">
                  <th className="py-2 pr-4">Name</th>
                  <th className="py-2 pr-4">Email</th>
                  <th className="py-2 pr-4">Role</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {members.map((m) => (
                  <tr key={m.user_id}>
                    <td className="py-2.5 pr-4 font-medium text-[var(--text-primary)]">
                      {m.full_name}
                    </td>
                    <td className="py-2.5 pr-4 text-[var(--text-secondary)]">{m.email}</td>
                    <td className="py-2.5 pr-4 uppercase text-[var(--text-secondary)]">{m.role}</td>
                    <td className="py-2.5">
                      <StatusBadge status={m.is_active ? "ACTIVE" : "INACTIVE"} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </SurfaceCard>
      </div>
    </AppShell>
  );
}
