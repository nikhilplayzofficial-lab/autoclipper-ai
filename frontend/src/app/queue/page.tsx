"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ChevronDown, ChevronRight, RefreshCw, Terminal } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch, ProcessingJob } from "@/lib/api";
import { useLiveSocket, LiveEvent } from "@/lib/ws";

function statusClass(status: string) {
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

export default function QueuePage() {
  const [jobs, setJobs] = useState<ProcessingJob[]>([]);
  const [filter, setFilter] = useState("all");
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [expandedDetail, setExpandedDetail] = useState<ProcessingJob | null>(null);

  const load = useCallback(async () => {
    try {
      const list = await apiFetch<ProcessingJob[]>(`/api/jobs?status=${filter}`);
      setJobs(list);
      if (expandedId) {
        const det = await apiFetch<ProcessingJob>(`/api/jobs/${expandedId}`);
        setExpandedDetail(det);
      }
    } catch {
      // ignore
    }
  }, [filter, expandedId]);

  useLiveSocket(
    useCallback(
      (ev: LiveEvent) => {
        if (ev.type === "job_update") load();
      },
      [load]
    )
  );

  useEffect(() => {
    load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [load]);

  const toggleExpand = async (id: string) => {
    if (expandedId === id) {
      setExpandedId(null);
      setExpandedDetail(null);
      return;
    }
    setExpandedId(id);
    const det = await apiFetch<ProcessingJob>(`/api/jobs/${id}`);
    setExpandedDetail(det);
  };

  const retry = async (id: string) => {
    await apiFetch(`/api/jobs/${id}/retry`, { method: "POST" });
    load();
  };

  return (
    <AppShell
      title="Processing Queue"
      subtitle="Live asynchronous background worker jobs, retries, and execution logs"
      actions={
        <button
          onClick={load}
          className="flex items-center gap-1.5 rounded-lg border border-white/[0.1] px-3 py-1.5 text-xs text-zinc-200 hover:bg-white/[0.05]"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      }
    >
      <div className="space-y-5">
        <div className="flex flex-wrap gap-1.5">
          {["all", "queued", "running", "completed", "failed"].map((st) => (
            <button
              key={st}
              onClick={() => setFilter(st)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition ${
                filter === st
                  ? "bg-zinc-100 text-zinc-950"
                  : "border border-white/[0.08] bg-zinc-900/50 text-zinc-400 hover:text-zinc-200"
              }`}
            >
              {st}
            </button>
          ))}
        </div>

        <div className="surface-card rounded-xl overflow-hidden">
          {jobs.length === 0 ? (
            <div className="px-6 py-14 text-center text-xs text-zinc-500">
              No processing jobs match this filter.
            </div>
          ) : (
            <div className="divide-y divide-white/[0.05]">
              {jobs.map((job) => {
                const open = expandedId === job.id;
                return (
                  <div key={job.id}>
                    <div className="flex flex-wrap items-center gap-4 px-5 py-4 hover:bg-white/[0.02]">
                      <button
                        onClick={() => toggleExpand(job.id)}
                        className="text-zinc-500 hover:text-zinc-200"
                      >
                        {open ? (
                          <ChevronDown className="h-4 w-4" />
                        ) : (
                          <ChevronRight className="h-4 w-4" />
                        )}
                      </button>

                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2.5">
                          <span className="text-sm font-medium text-zinc-100 capitalize">
                            {job.job_type.replaceAll("_", " ")}
                          </span>
                          <span
                            className={`rounded-md border px-2 py-0.5 text-[10px] font-medium capitalize ${statusClass(
                              job.status
                            )}`}
                          >
                            {job.status}
                          </span>
                          <span className="font-mono text-[10px] text-zinc-600">
                            attempt {job.attempts}/{job.max_attempts}
                          </span>
                        </div>
                        <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-zinc-500">
                          <span className="capitalize">{job.stage.replaceAll("_", " ")}</span>
                          <span>• {new Date(job.created_at).toLocaleString()}</span>
                        </div>
                        {job.error_message && (
                          <div className="mt-1 text-xs text-rose-400">{job.error_message}</div>
                        )}
                      </div>

                      <div className="w-32 shrink-0">
                        <div className="mb-1 flex justify-end font-mono text-[11px] text-zinc-400">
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

                      {job.status === "failed" && (
                        <button
                          onClick={() => retry(job.id)}
                          className="rounded-lg border border-white/[0.12] px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-white/[0.05]"
                        >
                          Retry
                        </button>
                      )}
                    </div>

                    {open && expandedDetail && (
                      <div className="border-t border-white/[0.05] bg-zinc-950/70 px-6 py-4">
                        <div className="mb-2 flex items-center gap-2 text-[11px] font-medium text-zinc-400">
                          <Terminal className="h-3.5 w-3.5" />
                          Execution Logs
                        </div>
                        <div className="space-y-1.5 font-mono text-[11px] max-h-64 overflow-y-auto">
                          {(expandedDetail.logs || []).length === 0 ? (
                            <div className="text-zinc-600">No log entries recorded.</div>
                          ) : (
                            expandedDetail.logs?.map((l) => (
                              <div key={l.id} className="flex gap-3">
                                <span className="shrink-0 text-zinc-600">
                                  {new Date(l.created_at).toLocaleTimeString()}
                                </span>
                                <span
                                  className={`shrink-0 w-14 ${
                                    l.level === "ERROR"
                                      ? "text-rose-400"
                                      : l.level === "WARNING"
                                        ? "text-amber-400"
                                        : "text-emerald-400"
                                  }`}
                                >
                                  [{l.level}]
                                </span>
                                <span className="text-zinc-300 break-words">{l.message}</span>
                              </div>
                            ))
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
