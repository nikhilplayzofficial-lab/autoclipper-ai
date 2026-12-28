"use client";

import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

interface AnalyticsData {
  score_distribution: Array<{ range: string; count: number }>;
  category_performance: Array<{ category: string; count: number; avg_score: number }>;
  music_usage: Array<{ slug: string; count: number }>;
  average_metrics: Record<string, number>;
  pipeline_funnel: Array<{ stage: string; count: number }>;
  job_stats: { completed: number; failed: number; running: number; queued: number };
}

export default function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsData | null>(null);

  useEffect(() => {
    apiFetch<AnalyticsData>("/api/dashboard/analytics")
      .then(setData)
      .catch(() => {});
  }, []);

  const metricRows = data?.average_metrics
    ? Object.entries(data.average_metrics).map(([key, value]) => ({
        metric: key.charAt(0).toUpperCase() + key.slice(1),
        score: value,
      }))
    : [];

  return (
    <AppShell
      title="Analytics"
      subtitle="Real metrics computed directly from your processed clips, scores, and pipeline jobs"
    >
      <div className="space-y-6">
        {/* Funnel row */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {(data?.pipeline_funnel || []).map((item) => (
            <div key={item.stage} className="surface-card rounded-xl p-4">
              <div className="text-[11px] font-medium text-zinc-500">{item.stage}</div>
              <div className="mt-2 font-mono text-2xl font-semibold text-zinc-100 tabular-nums">
                {item.count}
              </div>
            </div>
          ))}
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <div className="surface-card rounded-xl p-5">
            <h2 className="mb-1 text-sm font-semibold text-zinc-100">
              Viral Score Distribution
            </h2>
            <p className="mb-4 text-[11px] text-zinc-500">Clips grouped by composite 0–100 score</p>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data?.score_distribution || []}>
                  <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                  <XAxis dataKey="range" stroke="#71717a" fontSize={11} tickLine={false} axisLine={false} />
                  <YAxis stroke="#71717a" fontSize={11} tickLine={false} axisLine={false} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#111114",
                      border: "1px solid rgba(255,255,255,0.1)",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="count" fill="#10b981" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="surface-card rounded-xl p-5">
            <h2 className="mb-1 text-sm font-semibold text-zinc-100">
              Average 6-Parameter Profile
            </h2>
            <p className="mb-4 text-[11px] text-zinc-500">Mean AI scores across generated clips</p>
            <div className="h-64 w-full">
              {metricRows.length === 0 ? (
                <div className="flex h-full items-center justify-center text-xs text-zinc-500">
                  Process at least one video to view score metrics.
                </div>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={metricRows} layout="vertical">
                    <CartesianGrid stroke="rgba(255,255,255,0.05)" horizontal={false} />
                    <XAxis type="number" domain={[0, 100]} stroke="#71717a" fontSize={11} tickLine={false} axisLine={false} />
                    <YAxis type="category" dataKey="metric" stroke="#a1a1aa" fontSize={11} tickLine={false} axisLine={false} width={90} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#111114",
                        border: "1px solid rgba(255,255,255,0.1)",
                        borderRadius: "8px",
                        fontSize: "12px",
                      }}
                    />
                    <Bar dataKey="score" fill="#38bdf8" radius={[0, 6, 6, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <div className="surface-card rounded-xl p-5">
            <h2 className="mb-3 text-sm font-semibold text-zinc-100">
              Performance by Content Category
            </h2>
            {(data?.category_performance || []).length === 0 ? (
              <p className="text-xs text-zinc-500">No clips categorized yet.</p>
            ) : (
              <div className="divide-y divide-white/[0.05]">
                {data?.category_performance.map((row) => (
                  <div key={row.category} className="flex items-center justify-between py-2.5 text-xs">
                    <span className="font-medium text-zinc-200">{row.category}</span>
                    <div className="flex items-center gap-4 font-mono">
                      <span className="text-zinc-500">{row.count} clip(s)</span>
                      <span className="text-emerald-300">{row.avg_score} avg</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="surface-card rounded-xl p-5">
            <h2 className="mb-3 text-sm font-semibold text-zinc-100">
              Background Worker Health
            </h2>
            <div className="grid grid-cols-2 gap-3 text-xs">
              {[
                { label: "Completed Jobs", val: data?.job_stats.completed ?? 0, tone: "text-emerald-400" },
                { label: "Failed Jobs", val: data?.job_stats.failed ?? 0, tone: "text-rose-400" },
                { label: "Running Now", val: data?.job_stats.running ?? 0, tone: "text-sky-400" },
                { label: "Queued", val: data?.job_stats.queued ?? 0, tone: "text-amber-400" },
              ].map((s) => (
                <div key={s.label} className="rounded-lg bg-zinc-900/70 p-3.5">
                  <div className="text-[11px] text-zinc-500">{s.label}</div>
                  <div className={`mt-1 font-mono text-xl font-semibold ${s.tone}`}>{s.val}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
