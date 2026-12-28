"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Clapperboard,
  Cpu,
  ListChecks,
  Radio,
  Upload,
  Video,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { UploadVideoModal } from "@/components/UploadVideoModal";
import { apiFetch, Channel } from "@/lib/api";
import { useLiveSocket } from "@/lib/ws";

interface OverviewData {
  kpis: {
    channels_connected: number;
    videos_monitored: number;
    clips_generated: number;
    awaiting_approval: number;
    published_videos: number;
    active_jobs: number;
    connected_social_accounts: number;
    avg_viral_score: number;
  };
  system_status: {
    ai_provider: string;
    gemini_configured: boolean;
    openai_configured: boolean;
    whisper_enabled: boolean;
    youtube_api_configured: boolean;
    youtube_oauth_configured: boolean;
    instagram_oauth_configured: boolean;
    s3_configured: boolean;
    worker_mode: string;
  };
  category_breakdown: Array<{ category: string; key: string; count: number }>;
  recent_jobs: Array<{
    id: string;
    job_type: string;
    status: string;
    stage: string;
    progress: number;
    error_message: string;
    created_at: string;
  }>;
}

function statusPill(status: string) {
  switch (status) {
    case "completed":
      return "bg-emerald-500/10 text-emerald-300 border-emerald-500/20";
    case "running":
      return "bg-sky-500/10 text-sky-300 border-sky-500/20";
    case "queued":
      return "bg-amber-500/10 text-amber-300 border-amber-500/20";
    case "failed":
      return "bg-rose-500/10 text-rose-300 border-rose-500/20";
    default:
      return "bg-zinc-800 text-zinc-300 border-white/[0.08]";
  }
}

export default function DashboardPage() {
  const [data, setData] = useState<OverviewData | null>(null);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [uploadOpen, setUploadOpen] = useState(false);

  const load = useCallback(async () => {
    try {
      const [ov, chs] = await Promise.all([
        apiFetch<OverviewData>("/api/dashboard/overview"),
        apiFetch<Channel[]>("/api/channels"),
      ]);
      setData(ov);
      setChannels(chs);
    } catch {
      // handled by auth redirect
    }
  }, []);

  const { events } = useLiveSocket(
    useCallback(() => {
      load();
    }, [load])
  );

  useEffect(() => {
    load();
  }, [load]);

  const k = data?.kpis;
  const sys = data?.system_status;

  const cards = [
    { label: "Connected Channels", value: k?.channels_connected ?? 0, icon: Radio, href: "/channels" },
    { label: "Videos Monitored", value: k?.videos_monitored ?? 0, icon: Video, href: "/channels" },
    { label: "Clips Generated", value: k?.clips_generated ?? 0, icon: Clapperboard, href: "/approval" },
    { label: "Awaiting Approval", value: k?.awaiting_approval ?? 0, icon: ListChecks, href: "/approval", accent: true },
    { label: "Published Videos", value: k?.published_videos ?? 0, icon: CheckCircle2, href: "/published" },
    { label: "Active Jobs", value: k?.active_jobs ?? 0, icon: Activity, href: "/queue" },
  ];

  return (
    <AppShell
      title="Dashboard"
      subtitle="Autonomous pipeline overview & live processing activity"
      actions={
        <button
          onClick={() => setUploadOpen(true)}
          className="flex items-center gap-1.5 rounded-lg bg-zinc-100 px-3.5 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-white"
        >
          <Upload className="h-3.5 w-3.5" />
          Process Video
        </button>
      }
    >
      <div className="space-y-6">
        {/* KPI grid */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          {cards.map((c, idx) => {
            const Icon = c.icon;
            return (
              <motion.div
                key={c.label}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: idx * 0.03 }}
              >
                <Link
                  href={c.href}
                  className="surface-card surface-card-hover block rounded-xl p-4"
                >
                  <div className="flex items-center justify-between text-zinc-500">
                    <span className="text-[11px] font-medium">{c.label}</span>
                    <Icon className={`h-3.5 w-3.5 ${c.accent ? "text-emerald-400" : "text-zinc-500"}`} />
                  </div>
                  <div
                    className={`mt-2.5 font-mono text-2xl font-semibold tabular-nums tracking-tight ${
                      c.accent && c.value > 0 ? "text-emerald-400" : "text-zinc-100"
                    }`}
                  >
                    {c.value}
                  </div>
                </Link>
              </motion.div>
            );
          })}
        </div>

        {/* Main 2-column grid */}
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Recent processing activity */}
          <div className="surface-card rounded-xl lg:col-span-2 overflow-hidden">
            <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-3.5">
              <div>
                <h2 className="text-sm font-semibold text-zinc-100">Processing Activity</h2>
                <p className="text-[11px] text-zinc-500">
                  Background queue jobs persist even when you close the browser
                </p>
              </div>
              <Link
                href="/queue"
                className="flex items-center gap-1 text-xs font-medium text-zinc-400 hover:text-zinc-100"
              >
                View Queue <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            <div className="divide-y divide-white/[0.05]">
              {!data?.recent_jobs?.length ? (
                <div className="px-5 py-12 text-center">
                  <p className="text-sm text-zinc-400">No background jobs yet.</p>
                  <p className="mt-1 text-xs text-zinc-500">
                    Add a YouTube channel or upload an authorized video to trigger the autonomous pipeline.
                  </p>
                  <div className="mt-4 flex justify-center gap-2.5">
                    <Link
                      href="/channels"
                      className="rounded-lg border border-white/[0.1] px-3.5 py-2 text-xs font-medium text-zinc-200 hover:bg-white/[0.04]"
                    >
                      Add Channel
                    </Link>
                    <button
                      onClick={() => setUploadOpen(true)}
                      className="rounded-lg bg-zinc-100 px-3.5 py-2 text-xs font-semibold text-zinc-950 hover:bg-white"
                    >
                      Upload Video
                    </button>
                  </div>
                </div>
              ) : (
                data.recent_jobs.map((job) => (
                  <div key={job.id} className="flex items-center justify-between gap-4 px-5 py-3.5">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2.5">
                        <span className="text-xs font-medium text-zinc-200 capitalize">
                          {job.job_type.replaceAll("_", " ")}
                        </span>
                        <span
                          className={`rounded-md border px-2 py-0.5 text-[10px] font-medium capitalize ${statusPill(
                            job.status
                          )}`}
                        >
                          {job.status}
                        </span>
                      </div>
                      <div className="mt-1 flex items-center gap-2 text-[11px] text-zinc-500">
                        <span className="capitalize">{job.stage.replaceAll("_", " ")}</span>
                        {job.error_message && (
                          <span className="truncate text-rose-400">• {job.error_message}</span>
                        )}
                      </div>
                    </div>
                    <div className="w-28 shrink-0">
                      <div className="flex justify-end font-mono text-[10px] text-zinc-400 mb-1">
                        {job.progress}%
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-800">
                        <div
                          className={`h-full rounded-full transition-all ${
                            job.status === "failed"
                              ? "bg-rose-400"
                              : job.status === "completed"
                                ? "bg-emerald-400"
                                : "bg-sky-400"
                          }`}
                          style={{ width: `${job.progress}%` }}
                        />
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Engine status & live feed */}
          <div className="space-y-6">
            <div className="surface-card rounded-xl p-5">
              <div className="mb-3.5 flex items-center gap-2">
                <Cpu className="h-4 w-4 text-zinc-400" />
                <h2 className="text-sm font-semibold text-zinc-100">Pipeline Engines</h2>
              </div>
              <div className="space-y-2.5 text-xs">
                {[
                  {
                    label: "AI Analysis",
                    value:
                      sys?.ai_provider === "gemini"
                        ? "Gemini API"
                        : sys?.ai_provider === "openai"
                          ? "OpenAI API"
                          : "Local Signal + OpenCV",
                    ok: true,
                  },
                  {
                    label: "YouTube OAuth",
                    value: sys?.youtube_oauth_configured ? "Configured" : "Needs API Keys",
                    ok: !!sys?.youtube_oauth_configured,
                  },
                  {
                    label: "Instagram OAuth",
                    value: sys?.instagram_oauth_configured ? "Configured" : "Needs API Keys",
                    ok: !!sys?.instagram_oauth_configured,
                  },
                  {
                    label: "Object Storage",
                    value: sys?.s3_configured ? "S3 Connected" : "Local Storage",
                    ok: true,
                  },
                  {
                    label: "Avg Viral Score",
                    value: k?.avg_viral_score ? `${k.avg_viral_score} / 100` : "—",
                    ok: (k?.avg_viral_score || 0) >= 65,
                  },
                ].map((row) => (
                  <div key={row.label} className="flex items-center justify-between">
                    <span className="text-zinc-500">{row.label}</span>
                    <span
                      className={`font-mono text-[11px] ${
                        row.ok ? "text-zinc-200" : "text-amber-300"
                      }`}
                    >
                      {row.value}
                    </span>
                  </div>
                ))}
              </div>
              <Link
                href="/settings"
                className="mt-4 block w-full rounded-lg border border-white/[0.08] py-2 text-center text-xs font-medium text-zinc-300 transition hover:bg-white/[0.04]"
              >
                Configure Connections
              </Link>
            </div>

            <div className="surface-card rounded-xl p-5">
              <h2 className="mb-3 text-sm font-semibold text-zinc-100">Live Event Feed</h2>
              {events.length === 0 ? (
                <p className="text-xs text-zinc-500">
                  Connected via WebSocket. Real-time stage updates appear here as videos process.
                </p>
              ) : (
                <div className="space-y-2.5 max-h-56 overflow-y-auto">
                  {events.slice(0, 8).map((ev, i) => (
                    <div
                      key={i}
                      className="rounded-lg bg-zinc-900/70 px-3 py-2 text-[11px] leading-relaxed"
                    >
                      <div className="flex items-center justify-between text-zinc-400">
                        <span className="font-mono uppercase text-[10px] text-emerald-400">
                          {ev.type.replaceAll("_", " ")}
                        </span>
                        <span className="font-mono text-[10px] text-zinc-600">
                          {new Date(ev.receivedAt).toLocaleTimeString([], {
                            hour: "2-digit",
                            minute: "2-digit",
                            second: "2-digit",
                          })}
                        </span>
                      </div>
                      <div className="mt-0.5 text-zinc-300">
                        {String(ev.data.message || ev.data.title || ev.data.stage || "Update received")}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      <UploadVideoModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        channels={channels}
        onUploaded={load}
      />
    </AppShell>
  );
}
