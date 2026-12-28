"use client";

import React, { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  Check,
  Clock,
  Music,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import { InstagramIcon, YoutubeIcon } from "@/components/BrandIcons";
import { AppShell } from "@/components/AppShell";
import { ReEditModal } from "@/components/ReEditModal";
import { ScoreBreakdown } from "@/components/ScoreBreakdown";
import {
  apiFetch,
  AudioAsset,
  Clip,
  formatBytes,
  formatTime,
  mediaUrl,
} from "@/lib/api";
import { useLiveSocket, LiveEvent } from "@/lib/ws";

function scoreTone(score: number) {
  if (score >= 80) return "text-emerald-300 bg-emerald-500/15 border-emerald-500/25";
  if (score >= 65) return "text-sky-300 bg-sky-500/15 border-sky-500/25";
  return "text-amber-300 bg-amber-500/15 border-amber-500/25";
}

function ClipReviewCard({
  clip,
  audioAssets,
  onActionDone,
  onOpenReEdit,
}: {
  clip: Clip;
  audioAssets: AudioAsset[];
  onActionDone: (msg: string) => void;
  onOpenReEdit: (clip: Clip) => void;
}) {
  const [title, setTitle] = useState(clip.generated_title);
  const [ytTitle, setYtTitle] = useState(clip.youtube_title);
  const [igCaption, setIgCaption] = useState(clip.instagram_caption);
  const [hashtagsStr, setHashtagsStr] = useState((clip.hashtags || []).join(" "));
  const [platforms, setPlatforms] = useState<string[]>(["youtube", "instagram"]);
  const [busy, setBusy] = useState(false);

  const togglePlatform = (p: string) => {
    setPlatforms((prev) =>
      prev.includes(p) ? prev.filter((x) => x !== p) : [...prev, p]
    );
  };

  const handleApprove = async () => {
    if (!platforms.length) {
      onActionDone("Select Instagram, YouTube, or both before approving.");
      return;
    }
    setBusy(true);
    try {
      const tags = hashtagsStr
        .split(/[\s,]+/)
        .map((t) => t.trim())
        .filter(Boolean);
      await apiFetch(`/api/clips/${clip.id}/approve`, {
        method: "POST",
        body: JSON.stringify({
          platforms,
          generated_title: title,
          youtube_title: ytTitle,
          instagram_caption: igCaption,
          hashtags: tags,
        }),
      });
      onActionDone(`Queued publishing to ${platforms.join(" & ")}!`);
    } catch (err) {
      onActionDone(err instanceof Error ? err.message : "Approval failed");
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async () => {
    setBusy(true);
    try {
      await apiFetch(`/api/clips/${clip.id}/reject`, {
        method: "POST",
        body: JSON.stringify({ reason: "Rejected during review" }),
      });
      onActionDone("Clip rejected and removed from approval queue.");
    } catch (err) {
      onActionDone(err instanceof Error ? err.message : "Reject failed");
    } finally {
      setBusy(false);
    }
  };

  const musicAsset = audioAssets.find((a) => a.slug === clip.music_asset_slug);

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      className="surface-card overflow-hidden rounded-2xl grid lg:grid-cols-[310px_1fr]"
    >
      {/* Left: 9:16 real playable vertical preview */}
      <div className="relative bg-black flex flex-col items-center justify-center p-4 border-b lg:border-b-0 lg:border-r border-white/[0.06]">
        <div className="relative w-full max-w-[270px] aspect-[9/16] overflow-hidden rounded-xl border border-white/[0.1] bg-zinc-950 shadow-2xl">
          {clip.video_url ? (
            <video
              key={clip.updated_at}
              src={mediaUrl(clip.video_url)}
              poster={clip.thumbnail_url ? mediaUrl(clip.thumbnail_url) : undefined}
              controls
              playsInline
              preload="metadata"
              className="h-full w-full object-cover"
            />
          ) : (
            <div className="flex h-full items-center justify-center text-xs text-zinc-500">
              Rendering video...
            </div>
          )}
          <div className="pointer-events-none absolute left-2.5 top-2.5 flex items-center gap-1.5">
            <span
              className={`rounded-md border px-2 py-0.5 font-mono text-xs font-bold backdrop-blur-md ${scoreTone(
                clip.viral_score
              )}`}
            >
              {clip.viral_score}/100
            </span>
            <span className="rounded-md bg-black/70 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-zinc-200 backdrop-blur-md">
              {clip.category.replace("_", " ")}
            </span>
          </div>
        </div>
        <div className="mt-3 flex w-full max-w-[270px] items-center justify-between text-[11px] font-mono text-zinc-500">
          <span>
            {clip.width}×{clip.height} • MP4
          </span>
          <span>{formatBytes(clip.file_size_bytes)}</span>
        </div>
      </div>

      {/* Right: Metadata, Score, Platform selection & 3 Primary Actions */}
      <div className="flex flex-col justify-between p-6 space-y-5">
        <div className="space-y-5">
          {/* Source context header */}
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2 text-[11px] text-zinc-400">
                <span className="font-medium text-zinc-200">{clip.channel_name}</span>
                <span>•</span>
                <span className="truncate max-w-xs">{clip.source_title}</span>
              </div>
              <div className="mt-1 flex flex-wrap items-center gap-3 font-mono text-[11px] text-zinc-500">
                <span className="flex items-center gap-1">
                  <Clock className="h-3 w-3" />
                  {formatTime(clip.start_seconds)} – {formatTime(clip.end_seconds)} ({clip.duration_seconds.toFixed(1)}s)
                </span>
                <span className="flex items-center gap-1">
                  <Music className="h-3 w-3" />
                  {musicAsset?.name || clip.music_asset_slug || "No music"}
                </span>
                <span className="flex items-center gap-1">
                  <Sparkles className="h-3 w-3" />
                  {clip.analysis_engine}
                </span>
              </div>
            </div>
            <span className="rounded-md border border-white/[0.08] bg-zinc-900 px-2.5 py-1 text-[10px] font-medium uppercase tracking-wider text-zinc-300">
              {clip.status.replaceAll("_", " ")}
            </span>
          </div>

          {/* Editable metadata + 6-metric score */}
          <div className="grid gap-6 xl:grid-cols-[1.3fr_0.9fr]">
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-[11px] font-medium text-zinc-400">
                  Generated Title
                </label>
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="w-full rounded-lg border border-white/[0.08] bg-zinc-950/80 px-3 py-2 text-xs font-medium text-zinc-100 focus:border-emerald-500/50 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-medium text-zinc-400">
                  YouTube Shorts Title
                </label>
                <input
                  value={ytTitle}
                  onChange={(e) => setYtTitle(e.target.value)}
                  className="w-full rounded-lg border border-white/[0.08] bg-zinc-950/80 px-3 py-2 text-xs text-zinc-200 focus:border-emerald-500/50 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-medium text-zinc-400">
                  Instagram Caption
                </label>
                <textarea
                  rows={2}
                  value={igCaption}
                  onChange={(e) => setIgCaption(e.target.value)}
                  className="w-full rounded-lg border border-white/[0.08] bg-zinc-950/80 px-3 py-2 text-xs text-zinc-200 focus:border-emerald-500/50 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-medium text-zinc-400">
                  Hashtags
                </label>
                <input
                  value={hashtagsStr}
                  onChange={(e) => setHashtagsStr(e.target.value)}
                  className="w-full rounded-lg border border-white/[0.08] bg-zinc-950/80 px-3 py-2 font-mono text-[11px] text-sky-300 focus:border-emerald-500/50 focus:outline-none"
                />
              </div>
            </div>

            <div className="rounded-xl border border-white/[0.06] bg-zinc-950/50 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-zinc-200">AI Viral Breakdown</span>
                <span className="font-mono text-xs font-bold text-emerald-300">
                  {clip.viral_score}
                </span>
              </div>
              <ScoreBreakdown
                hook={clip.score_hook}
                engagement={clip.score_engagement}
                emotional={clip.score_emotional}
                storytelling={clip.score_storytelling}
                retention={clip.score_retention}
                quality={clip.score_quality}
                compact
              />
              {clip.reasoning && (
                <p className="border-t border-white/[0.06] pt-2.5 text-[11px] leading-relaxed text-zinc-400">
                  {clip.reasoning}
                </p>
              )}
              <div className="flex flex-wrap gap-1.5 pt-1">
                <span className="rounded bg-zinc-900 px-2 py-0.5 text-[10px] text-zinc-400">
                  Style: {clip.subtitle_style.replace("_", " ")}
                </span>
                <span className="rounded bg-zinc-900 px-2 py-0.5 text-[10px] text-zinc-400">
                  Grade: {clip.color_grade.replace("_", " ")}
                </span>
                {(clip.sfx_events || []).length > 0 && (
                  <span className="rounded bg-zinc-900 px-2 py-0.5 text-[10px] text-zinc-400">
                    {clip.sfx_events.length} SFX cue(s)
                  </span>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Platform Selector + Strictly 3 Primary Actions */}
        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-white/[0.06] pt-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] text-zinc-500 mr-1">Publish to:</span>
            <button
              type="button"
              onClick={() => togglePlatform("instagram")}
              className={`flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                platforms.includes("instagram")
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                  : "border-white/[0.08] bg-zinc-900 text-zinc-400"
              }`}
            >
              <InstagramIcon className="h-3.5 w-3.5" />
              Instagram
            </button>
            <button
              type="button"
              onClick={() => togglePlatform("youtube")}
              className={`flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                platforms.includes("youtube")
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                  : "border-white/[0.08] bg-zinc-900 text-zinc-400"
              }`}
            >
              <YoutubeIcon className="h-3.5 w-3.5" />
              YouTube
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              disabled={busy}
              onClick={handleReject}
              className="flex items-center gap-1.5 rounded-lg border border-white/[0.1] bg-zinc-900 px-4 py-2 text-xs font-semibold text-zinc-300 transition hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-300 disabled:opacity-50"
            >
              <X className="h-3.5 w-3.5" />
              REJECT
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => onOpenReEdit(clip)}
              className="flex items-center gap-1.5 rounded-lg border border-white/[0.14] bg-zinc-800/80 px-4 py-2 text-xs font-semibold text-zinc-100 transition hover:bg-zinc-700 disabled:opacity-50"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              RE-EDIT
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={handleApprove}
              className="flex items-center gap-1.5 rounded-lg bg-emerald-500 px-5 py-2 text-xs font-bold text-zinc-950 transition hover:bg-emerald-400 disabled:opacity-50"
            >
              <Check className="h-3.5 w-3.5 stroke-[2.5]" />
              APPROVE &amp; PUBLISH
            </button>
          </div>
        </div>
      </div>
    </motion.div>
  );
}

export default function ApprovalPage() {
  const [clips, setClips] = useState<Clip[]>([]);
  const [audioAssets, setAudioAssets] = useState<AudioAsset[]>([]);
  const [statusFilter, setStatusFilter] = useState("awaiting_approval");
  const [editingClip, setEditingClip] = useState<Clip | null>(null);
  const [toast, setToast] = useState("");

  const load = useCallback(async () => {
    try {
      const [cList, aList] = await Promise.all([
        apiFetch<Clip[]>(`/api/clips?status=${statusFilter}`),
        apiFetch<AudioAsset[]>("/api/assets/audio"),
      ]);
      setClips(cList);
      setAudioAssets(aList);
    } catch {
      // ignore
    }
  }, [statusFilter]);

  useLiveSocket(
    useCallback(
      (ev: LiveEvent) => {
        if (ev.type === "clip_ready" || ev.type === "job_update") load();
      },
      [load]
    )
  );

  useEffect(() => {
    load();
  }, [load]);

  const notify = (msg: string) => {
    setToast(msg);
    load();
    setTimeout(() => setToast(""), 4500);
  };

  return (
    <AppShell
      title="Approval Center"
      subtitle="Nothing publishes automatically. Review AI-edited 9:16 shorts and approve to publish."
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
        {toast && (
          <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200">
            {toast}
          </div>
        )}

        <div className="flex flex-wrap gap-1.5">
          {[
            { key: "awaiting_approval", label: "Awaiting Approval" },
            { key: "re_editing", label: "Re-Editing" },
            { key: "publishing", label: "Publishing" },
            { key: "published", label: "Published" },
            { key: "rejected", label: "Rejected" },
            { key: "all", label: "All Clips" },
          ].map((tab) => (
            <button
              key={tab.key}
              onClick={() => setStatusFilter(tab.key)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                statusFilter === tab.key
                  ? "bg-zinc-100 text-zinc-950"
                  : "border border-white/[0.08] bg-zinc-900/50 text-zinc-400 hover:text-zinc-200"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {clips.length === 0 ? (
          <div className="surface-card rounded-2xl px-6 py-16 text-center">
            <p className="text-sm font-medium text-zinc-300">
              No clips in “{statusFilter.replaceAll("_", " ")}”.
            </p>
            <p className="mt-1 text-xs text-zinc-500">
              Upload an authorized video from Dashboard or My Channels to generate edited 9:16 shorts.
            </p>
          </div>
        ) : (
          <div className="space-y-6">
            {clips.map((clip) => (
              <ClipReviewCard
                key={clip.id}
                clip={clip}
                audioAssets={audioAssets}
                onActionDone={notify}
                onOpenReEdit={(c) => setEditingClip(c)}
              />
            ))}
          </div>
        )}
      </div>

      {editingClip && (
        <ReEditModal
          clip={editingClip}
          audioAssets={audioAssets}
          onClose={() => setEditingClip(null)}
          onSaved={() => notify("Re-edit render queued! The updated short will reappear here shortly.")}
        />
      )}
    </AppShell>
  );
}
