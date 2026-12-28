"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AlertCircle, CheckCircle2, ExternalLink } from "lucide-react";
import { InstagramIcon, YoutubeIcon } from "@/components/BrandIcons";
import { AppShell } from "@/components/AppShell";
import { apiFetch, mediaUrl, Publication } from "@/lib/api";

function statusTone(status: string) {
  if (status === "published") return "bg-emerald-500/10 text-emerald-300 border-emerald-500/20";
  if (status === "uploading" || status === "pending")
    return "bg-sky-500/10 text-sky-300 border-sky-500/20";
  if (status === "blocked_no_account")
    return "bg-amber-500/10 text-amber-300 border-amber-500/20";
  return "bg-rose-500/10 text-rose-300 border-rose-500/20";
}

export default function PublishedPage() {
  const [items, setItems] = useState<Publication[]>([]);

  const load = useCallback(async () => {
    try {
      const data = await apiFetch<Publication[]>("/api/clips/published");
      setItems(data);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <AppShell
      title="Published Videos"
      subtitle="Upload history, live platform statuses, and publication error details"
      actions={
        <Link
          href="/approval"
          className="rounded-lg border border-white/[0.1] px-3 py-1.5 text-xs text-zinc-200 hover:bg-white/[0.05]"
        >
          Back to Approval
        </Link>
      }
    >
      <div className="surface-card rounded-xl overflow-hidden">
        {items.length === 0 ? (
          <div className="px-6 py-16 text-center">
            <CheckCircle2 className="mx-auto mb-3 h-7 w-7 text-zinc-600" />
            <p className="text-sm font-medium text-zinc-300">No publish attempts yet.</p>
            <p className="mt-1 text-xs text-zinc-500">
              Approve a clip in the Approval Center to publish it to your connected Instagram or YouTube account.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-white/[0.05]">
            {items.map((p) => (
              <div
                key={p.id}
                className="flex flex-wrap items-center justify-between gap-4 px-5 py-4"
              >
                <div className="flex min-w-0 items-center gap-4">
                  {p.thumbnail_url ? (
                    <img
                      src={mediaUrl(p.thumbnail_url)}
                      alt={p.title_used}
                      className="h-16 w-10 rounded-md object-cover border border-white/[0.08]"
                    />
                  ) : (
                    <div className="h-16 w-10 rounded-md bg-zinc-900 border border-white/[0.06]" />
                  )}
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      {p.platform === "youtube" ? (
                        <YoutubeIcon className="h-4 w-4 text-rose-400" />
                      ) : (
                        <InstagramIcon className="h-4 w-4 text-amber-300" />
                      )}
                      <span className="truncate text-sm font-medium text-zinc-100 max-w-md">
                        {p.title_used || p.clip_title || "Untitled Short"}
                      </span>
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-zinc-500">
                      <span className="capitalize">{p.platform}</span>
                      <span>• {new Date(p.created_at).toLocaleString()}</span>
                      {p.viral_score ? <span className="font-mono">• Score {p.viral_score}</span> : null}
                    </div>
                    {p.error_message && (
                      <div className="mt-1.5 flex items-center gap-1.5 text-[11px] text-amber-300">
                        <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                        <span>{p.error_message}</span>
                      </div>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-2.5">
                  <span
                    className={`rounded-md border px-2.5 py-0.5 text-[10px] font-medium capitalize ${statusTone(
                      p.status
                    )}`}
                  >
                    {p.status.replaceAll("_", " ")}
                  </span>
                  {p.published_url ? (
                    <a
                      href={p.published_url}
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-center gap-1 rounded-lg border border-white/[0.1] px-3 py-1.5 text-xs text-zinc-200 hover:bg-white/[0.05]"
                    >
                      Open <ExternalLink className="h-3 w-3" />
                    </a>
                  ) : p.status === "blocked_no_account" ? (
                    <Link
                      href="/settings"
                      className="rounded-lg bg-zinc-100 px-3 py-1.5 text-xs font-semibold text-zinc-950 hover:bg-white"
                    >
                      Connect Account
                    </Link>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
