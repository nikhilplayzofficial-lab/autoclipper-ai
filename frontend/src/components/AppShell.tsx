"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bell,
  CheckCircle2,
  Film,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Radio,
  Settings,
  X,
} from "lucide-react";
import { apiFetch, NotificationItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useLiveSocket, LiveEvent } from "@/lib/ws";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/channels", label: "My Channels", icon: Radio },
  { href: "/queue", label: "Processing Queue", icon: Activity },
  { href: "/approval", label: "Approval Center", icon: ListChecks },
  { href: "/published", label: "Published Videos", icon: CheckCircle2 },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({
  children,
  title,
  subtitle,
  actions,
}: {
  children: React.ReactNode;
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifs, setNotifs] = useState<NotificationItem[]>([]);
  const [awaitingCount, setAwaitingCount] = useState(0);

  const loadMeta = useCallback(async () => {
    if (!user) return;
    try {
      const [nList, ov] = await Promise.all([
        apiFetch<NotificationItem[]>("/api/dashboard/notifications"),
        apiFetch<{ kpis: { awaiting_approval: number } }>("/api/dashboard/overview"),
      ]);
      setNotifs(nList);
      setAwaitingCount(ov.kpis.awaiting_approval || 0);
    } catch {
      // silent
    }
  }, [user]);

  const { connected } = useLiveSocket(
    useCallback(
      (ev: LiveEvent) => {
        if (ev.type === "notification" || ev.type === "clip_ready" || ev.type === "job_update") {
          loadMeta();
        }
      },
      [loadMeta]
    )
  );

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  useEffect(() => {
    loadMeta();
  }, [loadMeta, pathname]);

  const unreadCount = notifs.filter((n) => !n.is_read).length;

  const markAllRead = async () => {
    try {
      await apiFetch("/api/dashboard/notifications/read-all", { method: "POST" });
      setNotifs((prev) => prev.map((n) => ({ ...n, is_read: true })));
    } catch {
      // ignore
    }
  };

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#09090b] text-zinc-400">
        <div className="flex items-center gap-3 text-sm">
          <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />
          Loading workspace...
        </div>
      </div>
    );
  }

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-[#0c0c0f] border-r border-white/[0.06]">
      <div>
        <div className="flex h-16 items-center gap-2.5 px-5 border-b border-white/[0.06]">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-zinc-100 text-zinc-950">
            <Film className="h-4 w-4 stroke-[2.2]" />
          </div>
          <div className="leading-tight">
            <div className="text-[13px] font-semibold tracking-tight text-zinc-100">
              AutoClipper
            </div>
            <div className="text-[10px] font-medium uppercase tracking-[0.14em] text-zinc-500">
              Autonomous AI
            </div>
          </div>
        </div>

        <nav className="space-y-0.5 p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`group flex items-center justify-between rounded-lg px-3 py-2 text-[13px] font-medium transition-colors ${
                  active
                    ? "bg-white/[0.07] text-zinc-50"
                    : "text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-200"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon
                    className={`h-4 w-4 ${
                      active ? "text-emerald-400" : "text-zinc-500 group-hover:text-zinc-300"
                    }`}
                  />
                  {item.label}
                </span>
                {item.href === "/approval" && awaitingCount > 0 && (
                  <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-300">
                    {awaitingCount}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="border-t border-white/[0.06] p-3 space-y-2.5">
        <div className="flex items-center justify-between rounded-lg bg-white/[0.03] px-3 py-2 text-[11px]">
          <span className="flex items-center gap-2 text-zinc-400">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                connected ? "bg-emerald-400" : "bg-amber-400"
              }`}
            />
            {connected ? "Live worker feed" : "Reconnecting..."}
          </span>
        </div>
        <div className="flex items-center justify-between px-2 py-1">
          <div className="min-w-0">
            <div className="truncate text-xs font-medium text-zinc-200">
              {user.full_name}
            </div>
            <div className="truncate text-[11px] text-zinc-500">{user.email}</div>
          </div>
          <button
            onClick={() => {
              logout();
              router.replace("/login");
            }}
            title="Sign out"
            className="rounded-md p-1.5 text-zinc-500 transition hover:bg-white/[0.06] hover:text-zinc-200"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#09090b] text-zinc-100">
      {/* Desktop sidebar */}
      <aside className="hidden w-60 shrink-0 lg:block sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-10 w-64 max-w-[80vw] h-full">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-4 z-20 rounded-md p-1 text-zinc-400 hover:text-zinc-100"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebarContent}
          </div>
        </div>
      )}

      {/* Main content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-white/[0.06] bg-[#09090b]/85 px-4 backdrop-blur-md sm:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-white/[0.08] p-1.5 text-zinc-300 lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-[16px] font-semibold tracking-tight text-zinc-100">
                {title}
              </h1>
              {subtitle && (
                <p className="truncate text-[12px] text-zinc-500">{subtitle}</p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {actions}
            <div className="relative">
              <button
                onClick={() => {
                  setNotifOpen((o) => !o);
                  if (!notifOpen && unreadCount > 0) markAllRead();
                }}
                className="relative flex h-9 w-9 items-center justify-center rounded-lg border border-white/[0.08] bg-zinc-900/70 text-zinc-300 transition hover:border-white/[0.16] hover:text-zinc-100"
                title="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-emerald-500 px-1 text-[10px] font-bold text-zinc-950">
                    {unreadCount}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 overflow-hidden rounded-xl border border-white/[0.1] bg-[#111114] shadow-2xl">
                  <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-2.5">
                    <span className="text-xs font-semibold text-zinc-200">Notifications</span>
                    <button
                      onClick={() => setNotifOpen(false)}
                      className="text-zinc-500 hover:text-zinc-200"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="max-h-72 overflow-y-auto divide-y divide-white/[0.05]">
                    {notifs.length === 0 ? (
                      <div className="px-4 py-6 text-center text-xs text-zinc-500">
                        No notifications yet.
                      </div>
                    ) : (
                      notifs.map((n) => (
                        <Link
                          key={n.id}
                          href={n.link || "/approval"}
                          onClick={() => setNotifOpen(false)}
                          className="block px-4 py-3 transition hover:bg-white/[0.03]"
                        >
                          <div className="text-xs font-medium text-zinc-200">{n.title}</div>
                          <div className="mt-0.5 text-[11px] leading-relaxed text-zinc-500">
                            {n.message}
                          </div>
                        </Link>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1380px] flex-1 px-4 py-6 sm:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
