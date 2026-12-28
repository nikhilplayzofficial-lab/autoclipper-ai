"use client";

import React, { useState } from "react";
import { RefreshCw, X } from "lucide-react";
import { apiFetch, AudioAsset, Clip } from "@/lib/api";

interface ReEditModalProps {
  clip: Clip;
  audioAssets: AudioAsset[];
  onClose: () => void;
  onSaved: () => void;
}

const SUBTITLE_STYLES = [
  { key: "viral_bold", label: "Viral Bold" },
  { key: "neon_aura", label: "Aura Emerald" },
  { key: "minimal_clean", label: "Minimal Clean" },
  { key: "comedy_pop", label: "Comedy Pop" },
  { key: "cinematic_gold", label: "Cinematic Gold" },
];

const COLOR_GRADES = [
  { key: "aura_dark", label: "Aura Dark" },
  { key: "cinematic_warm", label: "Cinematic Warm" },
  { key: "vibrant_pop", label: "Vibrant Pop" },
  { key: "soft_moody", label: "Soft Moody" },
  { key: "natural_film", label: "Natural Film" },
  { key: "crisp_clean", label: "Crisp Clean" },
  { key: "high_contrast", label: "High Contrast" },
];

export function ReEditModal({ clip, audioAssets, onClose, onSaved }: ReEditModalProps) {
  const [startS, setStartS] = useState(clip.start_seconds);
  const [endS, setEndS] = useState(clip.end_seconds);
  const [subtitleStyle, setSubtitleStyle] = useState(clip.subtitle_style);
  const [musicSlug, setMusicSlug] = useState(clip.music_asset_slug);
  const [colorGrade, setColorGrade] = useState(clip.color_grade);
  const [musicVol, setMusicVol] = useState(clip.music_volume);
  const [enableZoom, setEnableZoom] = useState(clip.enable_zoom);
  const [enableSubtitles, setEnableSubtitles] = useState(clip.enable_subtitles);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const musicOptions = audioAssets.filter((a) => a.asset_type === "music");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSaving(true);
    try {
      await apiFetch(`/api/clips/${clip.id}/re-edit`, {
        method: "POST",
        body: JSON.stringify({
          start_seconds: Number(startS),
          end_seconds: Number(endS),
          subtitle_style: subtitleStyle,
          music_asset_slug: musicSlug,
          color_grade: colorGrade,
          music_volume: Number(musicVol),
          enable_zoom: enableZoom,
          enable_subtitles: enableSubtitles,
        }),
      });
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to queue re-edit");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg overflow-hidden rounded-2xl border border-white/[0.1] bg-[#111114] shadow-2xl">
        <div className="flex items-center justify-between border-b border-white/[0.06] px-6 py-4">
          <div>
            <h2 className="text-sm font-semibold text-zinc-100">Re-Edit Clip</h2>
            <p className="truncate text-[11px] text-zinc-500">{clip.generated_title}</p>
          </div>
          <button onClick={onClose} className="rounded-md p-1 text-zinc-500 hover:text-zinc-200">
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 p-6">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">
                Start (seconds)
              </label>
              <input
                type="number"
                step="0.5"
                min={0}
                value={startS}
                onChange={(e) => setStartS(Number(e.target.value))}
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-100 focus:border-emerald-500/50 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">
                End (seconds)
              </label>
              <input
                type="number"
                step="0.5"
                min={1}
                value={endS}
                onChange={(e) => setEndS(Number(e.target.value))}
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-100 focus:border-emerald-500/50 focus:outline-none"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">
                Subtitle Style
              </label>
              <select
                value={subtitleStyle}
                onChange={(e) => setSubtitleStyle(e.target.value)}
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 text-xs text-zinc-100 focus:border-emerald-500/50 focus:outline-none"
              >
                {SUBTITLE_STYLES.map((s) => (
                  <option key={s.key} value={s.key}>
                    {s.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">
                Color Grade
              </label>
              <select
                value={colorGrade}
                onChange={(e) => setColorGrade(e.target.value)}
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 text-xs text-zinc-100 focus:border-emerald-500/50 focus:outline-none"
              >
                {COLOR_GRADES.map((g) => (
                  <option key={g.key} value={g.key}>
                    {g.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-zinc-300">
              Background Music Bed (Auto-ducked under speech)
            </label>
            <select
              value={musicSlug}
              onChange={(e) => setMusicSlug(e.target.value)}
              className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 text-xs text-zinc-100 focus:border-emerald-500/50 focus:outline-none"
            >
              <option value="">No background music</option>
              {musicOptions.map((m) => (
                <option key={m.slug} value={m.slug}>
                  {m.name} ({m.mood})
                </option>
              ))}
            </select>
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="font-medium text-zinc-300">Music Volume</span>
              <span className="font-mono text-zinc-400">{Math.round(musicVol * 100)}%</span>
            </div>
            <input
              type="range"
              min={0}
              max={0.45}
              step={0.02}
              value={musicVol}
              onChange={(e) => setMusicVol(Number(e.target.value))}
              className="w-full accent-emerald-400"
            />
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs text-zinc-300">
            <label className="flex items-center gap-2 rounded-lg bg-zinc-900/70 px-3 py-2.5">
              <input
                type="checkbox"
                checked={enableZoom}
                onChange={(e) => setEnableZoom(e.target.checked)}
                className="accent-emerald-400"
              />
              Dynamic punch-in zoom
            </label>
            <label className="flex items-center gap-2 rounded-lg bg-zinc-900/70 px-3 py-2.5">
              <input
                type="checkbox"
                checked={enableSubtitles}
                onChange={(e) => setEnableSubtitles(e.target.checked)}
                className="accent-emerald-400"
              />
              Burn animated subtitles
            </label>
          </div>

          {error && (
            <div className="rounded-lg border border-rose-500/20 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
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
              disabled={saving}
              className="flex items-center gap-1.5 rounded-lg bg-zinc-100 px-4 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-white disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${saving ? "animate-spin" : ""}`} />
              {saving ? "Queuing Render..." : "Re-Render Clip"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
