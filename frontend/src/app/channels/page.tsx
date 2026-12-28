"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Plus,
  Radio,
  RefreshCw,
  ShieldCheck,
  Trash2,
  Upload,
  ExternalLink,
  Video,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { UploadVideoModal } from "@/components/UploadVideoModal";
import { apiFetch, Channel, formatTime, SourceVideo } from "@/lib/api";

export default function ChannelsPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [videos, setVideos] = useState<SourceVideo[]>([]);
  const [channelUrl, setChannelUrl] = useState("");
  const [intervalMin, setIntervalMin] = useState(30);
  const [confirmed, setConfirmed] = useState(true);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");
  const [uploadOpen, setUploadOpen] = useState(false);
  const [presetVideo, setPresetVideo] = useState<{ id: string; title: string } | null>(null);

  const load = useCallback(async () => {
    try {
      const [chs, vids] = await Promise.all([
        apiFetch<Channel[]>("/api/channels"),
        apiFetch<SourceVideo[]>("/api/channels/videos"),
      ]);
      setChannels(chs);
      setVideos(vids);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleAddChannel = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setAdding(true);
    try {
      await apiFetch("/api/channels", {
        method: "POST",
        body: JSON.stringify({
          channel_url: channelUrl,
          poll_interval_minutes: intervalMin,
          authorized_confirmed: confirmed,
          is_monitoring: true,
        }),
      });
      setChannelUrl("");
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add channel");
    } finally {
      setAdding(false);
    }
  };

  const toggleMonitor = async (ch: Channel) => {
    await apiFetch(`/api/channels/${ch.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_monitoring: !ch.is_monitoring }),
    });
    load();
  };

  const syncNow = async (ch: Channel) => {
    await apiFetch(`/api/channels/${ch.id}/sync`, { method: "POST" });
    load();
  };

  const removeChannel = async (ch: Channel) => {
    await apiFetch(`/api/channels/${ch.id}`, { method: "DELETE" });
    load();
  };

  const statusBadge = (status: string) => {
    const map: Record<string, string> = {
      completed: "bg-emerald-500/10 text-emerald-300 border-emerald-500/20",
      analyzing: "bg-sky-500/10 text-sky-300 border-sky-500/20",
      editing: "bg-sky-500/10 text-sky-300 border-sky-500/20",
      queued: "bg-amber-500/10 text-amber-300 border-amber-500/20",
      awaiting_source: "bg-zinc-800 text-zinc-300 border-white/[0.1]",
      failed: "bg-rose-500/10 text-rose-300 border-rose-500/20",
    };
    return map[status] || "bg-zinc-800 text-zinc-300 border-white/[0.08]";
  };

  return (
    <AppShell
      title="My Channels"
      subtitle="Monitor YouTube channels via authorized feeds & process source videos"
      actions={
        <button
          onClick={() => {
            setPresetVideo(null);
            setUploadOpen(true);
          }}
          className="flex items-center gap-1.5 rounded-lg bg-zinc-100 px-3.5 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-white"
        >
          <Upload className="h-3.5 w-3.5" />
          Upload Authorized Video
        </button>
      }
    >
      <div className="space-y-6">
        {/* Add channel form */}
        <form onSubmit={handleAddChannel} className="surface-card rounded-xl p-5 space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row">
            <input
              type="text"
              required
              value={channelUrl}
              onChange={(e) => setChannelUrl(e.target.value)}
              placeholder="https://www.youtube.com/@channelhandle or UC... channel ID"
              className="flex-1 rounded-lg border border-white/[0.1] bg-zinc-950 px-3.5 py-2.5 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500/50 focus:outline-none"
            />
            <select
              value={intervalMin}
              onChange={(e) => setIntervalMin(Number(e.target.value))}
              className="rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2.5 text-xs text-zinc-200 focus:border-emerald-500/50 focus:outline-none"
            >
              <option value={15}>Check every 15m</option>
              <option value={30}>Check every 30m</option>
              <option value={60}>Check every 1h</option>
              <option value={360}>Check every 6h</option>
            </select>
            <button
              type="submit"
              disabled={adding}
              className="flex items-center justify-center gap-1.5 rounded-lg bg-zinc-100 px-5 py-2.5 text-xs font-semibold text-zinc-950 transition hover:bg-white disabled:opacity-50"
            >
              <Plus className="h-3.5 w-3.5" />
              {adding ? "Resolving..." : "Add Channel"}
            </button>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-zinc-500">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(e) => setConfirmed(e.target.checked)}
                className="accent-emerald-400"
              />
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              I own or have authorization to monitor and repurpose content from this channel.
            </label>
            <span>Monitors via YouTube Data API v3 / public Atom RSS feed (no DRM bypass).</span>
          </div>
          {error && (
            <div className="rounded-lg border border-rose-500/20 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}
        </form>

        {/* Monitored channels list */}
        <div className="surface-card rounded-xl overflow-hidden">
          <div className="border-b border-white/[0.06] px-5 py-3.5">
            <h2 className="text-sm font-semibold text-zinc-100">
              Connected Channels ({channels.length})
            </h2>
          </div>
          {channels.length === 0 ? (
            <div className="px-5 py-10 text-center text-xs text-zinc-500">
              No channels added yet. Paste a YouTube channel URL above to start monitoring uploads.
            </div>
          ) : (
            <div className="divide-y divide-white/[0.05]">
              {channels.map((ch) => (
                <div
                  key={ch.id}
                  className="flex flex-wrap items-center justify-between gap-4 px-5 py-4"
                >
                  <div className="flex min-w-0 items-center gap-3.5">
                    {ch.thumbnail_url ? (
                      <img
                        src={ch.thumbnail_url}
                        alt={ch.name}
                        className="h-10 w-10 rounded-full object-cover border border-white/[0.1]"
                      />
                    ) : (
                      <div className="flex h-10 w-10 items-center justify-center rounded-full bg-zinc-800 text-zinc-400">
                        <Radio className="h-4 w-4" />
                      </div>
                    )}
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <a
                          href={ch.channel_url}
                          target="_blank"
                          rel="noreferrer"
                          className="truncate text-sm font-medium text-zinc-100 hover:underline flex items-center gap-1"
                        >
                          {ch.name}
                          <ExternalLink className="h-3 w-3 text-zinc-500" />
                        </a>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                            ch.is_monitoring
                              ? "bg-emerald-500/10 text-emerald-300"
                              : "bg-zinc-800 text-zinc-400"
                          }`}
                        >
                          {ch.is_monitoring ? "Monitoring" : "Paused"}
                        </span>
                      </div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-3 text-[11px] text-zinc-500 font-mono">
                        <span>{ch.youtube_channel_id}</span>
                        <span>{ch.videos_discovered} videos</span>
                        <span>every {ch.poll_interval_minutes}m</span>
                      </div>
                      {ch.last_error && (
                        <div className="mt-1 text-[11px] text-amber-300">{ch.last_error}</div>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => syncNow(ch)}
                      className="flex items-center gap-1.5 rounded-lg border border-white/[0.1] px-3 py-1.5 text-xs text-zinc-200 hover:bg-white/[0.05]"
                    >
                      <RefreshCw className="h-3 w-3" /> Sync
                    </button>
                    <button
                      onClick={() => toggleMonitor(ch)}
                      className="rounded-lg border border-white/[0.1] px-3 py-1.5 text-xs text-zinc-300 hover:bg-white/[0.05]"
                    >
                      {ch.is_monitoring ? "Pause" : "Resume"}
                    </button>
                    <button
                      onClick={() => removeChannel(ch)}
                      title="Remove channel"
                      className="rounded-lg border border-white/[0.08] p-1.5 text-zinc-500 hover:border-rose-500/30 hover:text-rose-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Source videos */}
        <div className="surface-card rounded-xl overflow-hidden">
          <div className="border-b border-white/[0.06] px-5 py-3.5">
            <h2 className="text-sm font-semibold text-zinc-100">
              Source Videos ({videos.length})
            </h2>
            <p className="text-[11px] text-zinc-500">
              Discovered channel uploads and uploaded authorized source files ready for AI clipping.
            </p>
          </div>
          {videos.length === 0 ? (
            <div className="px-5 py-10 text-center text-xs text-zinc-500">
              No videos tracked yet.
            </div>
          ) : (
            <div className="divide-y divide-white/[0.05]">
              {videos.map((v) => (
                <div
                  key={v.id}
                  className="flex flex-wrap items-center justify-between gap-4 px-5 py-3.5"
                >
                  <div className="flex min-w-0 items-center gap-3.5">
                    {v.thumbnail_url ? (
                      <img
                        src={v.thumbnail_url}
                        alt={v.title}
                        className="h-12 w-20 rounded-md object-cover border border-white/[0.08]"
                      />
                    ) : (
                      <div className="flex h-12 w-20 items-center justify-center rounded-md bg-zinc-900 border border-white/[0.06] text-zinc-500">
                        <Video className="h-4 w-4" />
                      </div>
                    )}
                    <div className="min-w-0">
                      <div className="truncate text-sm font-medium text-zinc-200 max-w-md">
                        {v.title}
                      </div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-zinc-500">
                        <span className="font-mono uppercase text-[10px]">{v.source_type}</span>
                        {v.duration_seconds > 0 && (
                          <span className="font-mono">• {formatTime(v.duration_seconds)}</span>
                        )}
                        {v.width > 0 && (
                          <span className="font-mono">
                            • {v.width}×{v.height}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2.5">
                    <span
                      className={`rounded-md border px-2 py-0.5 text-[10px] font-medium capitalize ${statusBadge(
                        v.status
                      )}`}
                    >
                      {v.status.replaceAll("_", " ")}
                    </span>
                    {v.status === "awaiting_source" && (
                      <button
                        onClick={() => {
                          setPresetVideo({ id: v.id, title: v.title });
                          setUploadOpen(true);
                        }}
                        className="rounded-lg bg-zinc-100 px-3 py-1.5 text-[11px] font-semibold text-zinc-950 hover:bg-white"
                      >
                        Attach Source MP4
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <UploadVideoModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        channels={channels}
        presetSourceVideoId={presetVideo?.id}
        presetTitle={presetVideo?.title}
        onUploaded={load}
      />
    </AppShell>
  );
}
