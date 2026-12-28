"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Link2,
  Music,
  Save,
  Unlink,
  Volume2,
} from "lucide-react";
import { InstagramIcon, YoutubeIcon } from "@/components/BrandIcons";
import { AppShell } from "@/components/AppShell";
import {
  apiFetch,
  AudioAsset,
  mediaUrl,
  SocialAccountStatus,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function SettingsPage() {
  const { user, refreshUser } = useAuth();
  const [accounts, setAccounts] = useState<SocialAccountStatus[]>([]);
  const [audioAssets, setAudioAssets] = useState<AudioAsset[]>([]);
  const [prefs, setPrefs] = useState({
    default_subtitle_style: "viral_bold",
    default_language: "auto",
    min_clip_score: 55,
    max_clips_per_video: 5,
    default_poll_interval_minutes: 30,
  });
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const load = useCallback(async () => {
    try {
      const [accts, assets] = await Promise.all([
        apiFetch<SocialAccountStatus[]>("/api/social/accounts"),
        apiFetch<AudioAsset[]>("/api/assets/audio"),
      ]);
      setAccounts(accts);
      setAudioAssets(assets);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
    if (user?.preferences) {
      setPrefs({
        default_subtitle_style: user.preferences.default_subtitle_style || "viral_bold",
        default_language: user.preferences.default_language || "auto",
        min_clip_score: user.preferences.min_clip_score ?? 55,
        max_clips_per_video: user.preferences.max_clips_per_video ?? 5,
        default_poll_interval_minutes: user.preferences.default_poll_interval_minutes ?? 30,
      });
    }
  }, [load, user]);

  const connectOAuth = async (platform: string) => {
    setErr("");
    try {
      const res = await apiFetch<{ auth_url: string }>(`/api/social/${platform}/auth-url`);
      window.location.href = res.auth_url;
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not start OAuth flow");
    }
  };

  const disconnect = async (platform: string) => {
    await apiFetch(`/api/social/${platform}`, { method: "DELETE" });
    setMsg(`${platform} disconnected.`);
    load();
  };

  const savePrefs = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    setMsg("");
    try {
      await apiFetch("/api/auth/preferences", {
        method: "PATCH",
        body: JSON.stringify(prefs),
      });
      await refreshUser();
      setMsg("Pipeline preferences saved.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to save preferences");
    }
  };

  return (
    <AppShell
      title="Settings"
      subtitle="Connect official Instagram & YouTube OAuth accounts, configure AI pipeline defaults, and preview audio assets"
    >
      <div className="space-y-6">
        {msg && (
          <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200">
            {msg}
          </div>
        )}
        {err && (
          <div className="rounded-xl border border-amber-500/25 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
            {err}
          </div>
        )}

        {/* OAuth Social Accounts */}
        <section className="space-y-3">
          <h2 className="text-sm font-semibold text-zinc-100">Connected Social Accounts</h2>
          <p className="text-xs text-zinc-500">
            Uses official Google OAuth 2.0 &amp; Meta Graph API OAuth. Tokens are encrypted with Fernet; passwords are never stored.
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            {accounts.map((acct) => {
              const isYT = acct.platform === "youtube";
              const connected = acct.status === "connected";
              return (
                <div key={acct.platform} className="surface-card rounded-xl p-5 flex flex-col justify-between gap-4">
                  <div className="space-y-3">
                    <div className="flex items-start justify-between">
                      <div className="flex items-center gap-3">
                        <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-white/[0.08] bg-zinc-900">
                          {isYT ? (
                            <YoutubeIcon className="h-5 w-5 text-rose-400" />
                          ) : (
                            <InstagramIcon className="h-5 w-5 text-amber-300" />
                          )}
                        </div>
                        <div>
                          <div className="text-sm font-semibold text-zinc-100">
                            {isYT ? "YouTube Shorts" : "Instagram Reels"}
                          </div>
                          <div className="text-[11px] text-zinc-500">
                            {connected
                              ? `${acct.account_name} ${acct.account_handle}`
                              : acct.configured
                                ? "Ready to connect via OAuth"
                                : "OAuth credentials not set in .env"}
                          </div>
                        </div>
                      </div>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[10px] font-medium ${
                          connected
                            ? "bg-emerald-500/15 text-emerald-300"
                            : acct.configured
                              ? "bg-sky-500/15 text-sky-300"
                              : "bg-zinc-800 text-zinc-400"
                        }`}
                      >
                        {connected ? "Connected" : acct.configured ? "Disconnected" : "Not configured"}
                      </span>
                    </div>

                    {acct.setup_hint && !connected && (
                      <div className="rounded-lg bg-zinc-950/70 border border-white/[0.05] px-3 py-2 text-[11px] leading-relaxed text-zinc-400">
                        {acct.setup_hint}
                      </div>
                    )}
                  </div>

                  <div className="flex justify-end">
                    {connected ? (
                      <button
                        onClick={() => disconnect(acct.platform)}
                        className="flex items-center gap-1.5 rounded-lg border border-white/[0.1] px-3.5 py-2 text-xs font-medium text-zinc-300 hover:border-rose-500/40 hover:text-rose-300"
                      >
                        <Unlink className="h-3.5 w-3.5" /> Disconnect
                      </button>
                    ) : (
                      <button
                        onClick={() => connectOAuth(acct.platform)}
                        className="flex items-center gap-1.5 rounded-lg bg-zinc-100 px-3.5 py-2 text-xs font-semibold text-zinc-950 hover:bg-white"
                      >
                        <Link2 className="h-3.5 w-3.5" />
                        Connect {isYT ? "YouTube" : "Instagram"}
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Pipeline Defaults */}
        <form onSubmit={savePrefs} className="surface-card rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-zinc-100">Automation &amp; Editing Defaults</h2>
              <p className="text-[11px] text-zinc-500">
                Applied automatically when analyzing and rendering newly discovered videos.
              </p>
            </div>
            <button
              type="submit"
              className="flex items-center gap-1.5 rounded-lg bg-zinc-100 px-4 py-2 text-xs font-semibold text-zinc-950 hover:bg-white"
            >
              <Save className="h-3.5 w-3.5" /> Save Defaults
            </button>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">
                Default Subtitle Style
              </label>
              <select
                value={prefs.default_subtitle_style}
                onChange={(e) => setPrefs({ ...prefs, default_subtitle_style: e.target.value })}
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 text-xs text-zinc-100 focus:outline-none"
              >
                <option value="viral_bold">Viral Bold</option>
                <option value="neon_aura">Aura Emerald</option>
                <option value="minimal_clean">Minimal Clean</option>
                <option value="comedy_pop">Comedy Pop</option>
                <option value="cinematic_gold">Cinematic Gold</option>
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">
                Default Language
              </label>
              <select
                value={prefs.default_language}
                onChange={(e) => setPrefs({ ...prefs, default_language: e.target.value })}
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 text-xs text-zinc-100 focus:outline-none"
              >
                <option value="auto">Auto-detect</option>
                <option value="en">English</option>
                <option value="hi">Hindi</option>
                <option value="hinglish">Hinglish</option>
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">
                Min Viral Score (0–100)
              </label>
              <input
                type="number"
                min={0}
                max={100}
                value={prefs.min_clip_score}
                onChange={(e) => setPrefs({ ...prefs, min_clip_score: Number(e.target.value) })}
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-100 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">
                Max Clips / Video
              </label>
              <input
                type="number"
                min={1}
                max={20}
                value={prefs.max_clips_per_video}
                onChange={(e) => setPrefs({ ...prefs, max_clips_per_video: Number(e.target.value) })}
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-100 focus:outline-none"
              />
            </div>
          </div>
        </form>

        {/* Reusable Royalty-Free Audio & SFX Library */}
        <section className="surface-card rounded-xl overflow-hidden">
          <div className="border-b border-white/[0.06] px-5 py-3.5 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-zinc-100">
                Reusable Royalty-Free Music &amp; SFX Library ({audioAssets.length})
              </h2>
              <p className="text-[11px] text-zinc-500">
                Synthesized CC0 audio beds &amp; impact effects automatically matched to clip mood and ducked under speech.
              </p>
            </div>
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="divide-y divide-white/[0.05]">
            {audioAssets.map((a) => (
              <div
                key={a.id}
                className="flex flex-wrap items-center justify-between gap-4 px-5 py-3.5"
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-zinc-900 border border-white/[0.06] text-zinc-400">
                    {a.asset_type === "music" ? (
                      <Music className="h-3.5 w-3.5 text-emerald-400" />
                    ) : (
                      <Volume2 className="h-3.5 w-3.5 text-sky-400" />
                    )}
                  </span>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-medium text-zinc-100">{a.name}</span>
                      <span className="rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[10px] uppercase text-zinc-400">
                        {a.asset_type}
                      </span>
                      <span className="rounded bg-zinc-900 px-1.5 py-0.5 text-[10px] text-zinc-400 capitalize">
                        {a.mood.replace("_", " ")}
                      </span>
                    </div>
                    <p className="truncate text-[11px] text-zinc-500 max-w-lg">{a.description}</p>
                  </div>
                </div>
                <audio
                  controls
                  preload="none"
                  src={mediaUrl(a.preview_url)}
                  className="h-8 w-56 opacity-85"
                />
              </div>
            ))}
          </div>
        </section>
      </div>
    </AppShell>
  );
}
