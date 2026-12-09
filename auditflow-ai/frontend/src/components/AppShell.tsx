"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  BookOpen,
  FileBarChart,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Package,
  Settings,
  ShieldCheck,
  Sun,
  X,
} from "lucide-react";
import { useAuth } from "@/lib/auth";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/shipments", label: "Shipments", icon: Package },
  { href: "/findings", label: "Findings & Review", icon: AlertTriangle },
  { href: "/rules", label: "Rule Catalogue", icon: BookOpen },
  { href: "/research", label: "Research Eval", icon: FlaskConical },
  { href: "/reports", label: "Reports", icon: FileBarChart },
  { href: "/audit-logs", label: "Audit Logs", icon: ShieldCheck },
  { href: "/settings", label: "Organization", icon: Settings },
  { href: "/system", label: "System Health", icon: Activity },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [dark, setDark] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const saved = typeof window !== "undefined" ? localStorage.getItem("auditflow_theme") : null;
    const isDark = saved === "dark";
    setDark(isDark);
    document.documentElement.classList.toggle("dark", isDark);
  }, []);

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  const toggleTheme = () => {
    const next = !dark;
    setDark(next);
    if (typeof window !== "undefined") {
      localStorage.setItem("auditflow_theme", next ? "dark" : "light");
    }
    document.documentElement.classList.toggle("dark", next);
  };

  if (loading || !user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--bg-app)]">
        <div className="text-sm text-[var(--text-muted)]">Loading AuditFlow AI workspace...</div>
      </div>
    );
  }

  const sidebarContent = (
    <div className="h-full flex flex-col bg-[var(--bg-sidebar)] text-[var(--text-sidebar)] border-r border-slate-800">
      <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between gap-2">
        <Link href="/dashboard" className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-lg bg-[var(--accent)] flex items-center justify-center font-semibold text-white text-sm shrink-0">
            A
          </div>
          <div className="min-w-0">
            <div className="font-semibold tracking-tight text-sm text-white">AuditFlow AI</div>
            <div className="text-xs text-[var(--text-sidebar-muted)] truncate">
              {user.organization.name}
            </div>
          </div>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation menu"
          className="lg:hidden p-1.5 rounded-md text-slate-300 hover:bg-slate-800 hover:text-white"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <nav aria-label="Primary navigation" className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = pathname === item.href || pathname.startsWith(item.href + "/");
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={`flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                active
                  ? "bg-[var(--accent)] text-white"
                  : "text-slate-300 hover:bg-[var(--bg-sidebar-hover)] hover:text-white"
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" aria-hidden="true" />
              <span className="truncate">{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="p-4 border-t border-slate-800 space-y-3">
        <div className="text-xs space-y-0.5">
          <div className="font-medium text-slate-100 truncate">{user.full_name}</div>
          <div className="text-[var(--text-sidebar-muted)] uppercase text-[11px] tracking-wider">
            {user.role.replace(/_/g, " ")}
          </div>
        </div>
        <div className="flex items-center justify-between gap-2">
          <button
            onClick={toggleTheme}
            type="button"
            aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
            className="p-2 rounded-md bg-slate-800 hover:bg-slate-700 text-slate-200 transition-colors cursor-pointer"
          >
            {dark ? <Sun className="w-4 h-4" aria-hidden="true" /> : <Moon className="w-4 h-4" aria-hidden="true" />}
          </button>
          <button
            onClick={async () => {
              await logout();
              router.push("/login");
            }}
            type="button"
            className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded-md bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-100 transition-colors cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5" aria-hidden="true" />
            Sign out
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[var(--bg-app)] text-[var(--text-primary)]">
      {/* Desktop sidebar */}
      <aside className="hidden lg:block w-64 shrink-0">{sidebarContent}</aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-50 flex">
          <div
            className="fixed inset-0 bg-slate-950/60"
            aria-hidden="true"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative w-64 max-w-[80vw] h-full z-10">{sidebarContent}</aside>
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        <header className="min-h-14 border-b border-[var(--border)] bg-[var(--bg-surface)] px-4 sm:px-6 py-2 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden p-2 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] hover:bg-[var(--bg-surface-secondary)]"
            >
              <Menu className="w-4 h-4" aria-hidden="true" />
            </button>
            <p className="text-xs text-[var(--text-muted)] truncate">
              Pre-filing trade document verification — internal review support only
            </p>
          </div>
          <span className="text-xs px-2.5 py-1 rounded-full bg-[var(--bg-surface-secondary)] border border-[var(--border)] text-[var(--text-secondary)] font-medium shrink-0">
            {user.organization.country_code} Profile
          </span>
        </header>
        <main className="flex-1 p-4 sm:p-6 overflow-x-hidden">{children}</main>
      </div>
    </div>
  );
}
