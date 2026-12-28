"use client";

import React, { useState } from "react";
import { Upload, X, ShieldCheck, Link2, FileVideo } from "lucide-react";
import { apiFetch, Channel } from "@/lib/api";

interface UploadVideoModalProps {
  open: boolean;
  onClose: () => void;
  channels: Channel[];
  presetSourceVideoId?: string;
  presetTitle?: string;
  onUploaded: () => void;
}

export function UploadVideoModal({
  open,
  onClose,
  channels,
  presetSourceVideoId,
  presetTitle,
  onUploaded,
}: UploadVideoModalProps) {
  const [mode, setMode] = useState<"file" | "url">("file");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState(presetTitle || "");
  const [channelId, setChannelId] = useState("");
  const [language, setLanguage] = useState("auto");
  const [transcript, setTranscript] = useState("");
  const [confirmed, setConfirmed] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (!confirmed) {
      setError("Please confirm you own or have permission to repurpose this video.");
      return;
    }
    setSubmitting(true);
    try {
      if (mode === "file") {
        if (!file) {
          setError("Choose an MP4, MOV, MKV, or WEBM video file.");
          setSubmitting(false);
          return;
        }
        const fd = new FormData();
        fd.append("file", file);
        fd.append("title", title.trim() || file.name.replace(/\.[^.]+$/, ""));
        fd.append("channel_id", channelId);
        fd.append("source_video_id", presetSourceVideoId || "");
        fd.append("language", language);
        fd.append("transcript_text", transcript);
        fd.append("authorized_confirmed", String(confirmed));
        await apiFetch("/api/channels/videos/upload", { method: "POST", body: fd });
      } else {
        await apiFetch("/api/channels/videos/import-url", {
          method: "POST",
          body: JSON.stringify({
            url,
            title: title.trim() || "Imported Authorized Video",
            channel_id: channelId || null,
            language,
            transcript_text: transcript || null,
            authorized_confirmed: confirmed,
          }),
        });
      }
      onUploaded();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-xl overflow-hidden rounded-2xl border border-white/[0.1] bg-[#111114] shadow-2xl">
        <div className="flex items-center justify-between border-b border-white/[0.06] px-6 py-4">
          <div>
            <h2 className="text-sm font-semibold text-zinc-100">
              {presetSourceVideoId ? "Attach Authorized Source Video" : "Process Authorized Video"}
            </h2>
            <p className="text-[11px] text-zinc-500">
              Triggers AI viral moment detection, face-tracked 9:16 crop, subtitles, music &amp; SFX.
            </p>
          </div>
          <button onClick={onClose} className="rounded-md p-1 text-zinc-500 hover:text-zinc-200">
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 p-6">
          {!presetSourceVideoId && (
            <div className="grid grid-cols-2 gap-1 rounded-lg bg-zinc-900 p-1">
              <button
                type="button"
                onClick={() => setMode("file")}
                className={`flex items-center justify-center gap-2 rounded-md py-1.5 text-xs font-medium transition ${
                  mode === "file" ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                <FileVideo className="h-3.5 w-3.5" />
                Upload File
              </button>
              <button
                type="button"
                onClick={() => setMode("url")}
                className={`flex items-center justify-center gap-2 rounded-md py-1.5 text-xs font-medium transition ${
                  mode === "url" ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                <Link2 className="h-3.5 w-3.5" />
                Direct Media URL
              </button>
            </div>
          )}

          {mode === "file" ? (
            <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-white/[0.14] bg-zinc-950/60 px-4 py-6 text-center transition hover:border-emerald-500/40">
              <Upload className="mb-2 h-5 w-5 text-zinc-400" />
              <span className="text-xs font-medium text-zinc-200">
                {file ? file.name : "Select MP4, MOV, MKV, or WEBM"}
              </span>
              <span className="mt-1 text-[11px] text-zinc-500">
                {file ? `${(file.size / 1024 / 1024).toFixed(1)} MB` : "Click to browse authorized video file"}
              </span>
              <input
                type="file"
                accept="video/mp4,video/quicktime,video/x-matroska,video/webm,.mp4,.mov,.mkv,.webm"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0] || null;
                  setFile(f);
                  if (f && !title) setTitle(f.name.replace(/\.[^.]+$/, ""));
                }}
              />
            </label>
          ) : (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">
                Direct MP4 URL (Non-DRM, Authorized)
              </label>
              <input
                type="url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://cdn.example.com/my-video.mp4"
                required
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500/50 focus:outline-none"
              />
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">Video Title</label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Podcast Ep. 12 — Mindset Shift"
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500/50 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">Spoken Language</label>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 text-xs text-zinc-100 focus:border-emerald-500/50 focus:outline-none"
              >
                <option value="auto">Auto-detect</option>
                <option value="en">English</option>
                <option value="hi">Hindi</option>
                <option value="hinglish">Hinglish (Mixed)</option>
              </select>
            </div>
          </div>

          {!presetSourceVideoId && channels.length > 0 && (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">
                Associate with Channel (Optional)
              </label>
              <select
                value={channelId}
                onChange={(e) => setChannelId(e.target.value)}
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 text-xs text-zinc-100 focus:border-emerald-500/50 focus:outline-none"
              >
                <option value="">Standalone authorized upload</option>
                {channels.map((ch) => (
                  <option key={ch.id} value={ch.id}>
                    {ch.name}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div>
            <label className="mb-1.5 block text-xs font-medium text-zinc-300">
              Transcript / SRT (Optional)
            </label>
            <textarea
              rows={3}
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder="Paste plain text or SRT captions for instant word-by-word animated subtitles (optional if OpenAI/Gemini/Whisper STT is configured)."
              className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500/50 focus:outline-none"
            />
          </div>

          <label className="flex items-start gap-2.5 rounded-lg bg-zinc-900/70 p-3 text-[11px] text-zinc-400">
            <input
              type="checkbox"
              checked={confirmed}
              onChange={(e) => setConfirmed(e.target.checked)}
              className="mt-0.5 accent-emerald-500"
            />
            <span className="flex items-start gap-1.5">
              <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
              I confirm I own or have explicit permission to clip and repurpose this video content.
            </span>
          </label>

          {error && (
            <div className="rounded-lg bg-rose-500/10 px-3 py-2 text-xs text-rose-300 border border-rose-500/20">
              {error}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-white/[0.1] px-4 py-2 text-xs font-medium text-zinc-300 hover:bg-white/[0.04]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-zinc-100 px-4 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-white disabled:opacity-50"
            >
              {submitting ? "Uploading & Queuing..." : "Start AI Pipeline"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
