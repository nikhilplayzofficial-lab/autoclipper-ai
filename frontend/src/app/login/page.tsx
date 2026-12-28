"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { motion } from "framer-motion";
import { ArrowRight, Film, Lock, ShieldCheck, Wand2 } from "lucide-react";
import { YoutubeIcon } from "@/components/BrandIcons";
import { useAuth } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const { login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("register");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(email, fullName, password);
      }
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid min-h-screen bg-[#09090b] text-zinc-100 lg:grid-cols-2">
      {/* Left editorial showcase */}
      <div className="relative hidden flex-col justify-between border-r border-white/[0.06] bg-[#0c0c0f] p-12 lg:flex">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-zinc-100 text-zinc-950">
            <Film className="h-4.5 w-4.5 stroke-[2.2]" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-zinc-100">AutoClipper AI</div>
            <div className="text-[10px] uppercase tracking-[0.16em] text-zinc-500">
              Autonomous Clipping Studio
            </div>
          </div>
        </div>

        <div className="max-w-md space-y-6">
          <h1 className="text-4xl font-semibold leading-[1.12] tracking-[-0.03em] text-zinc-100">
            Add your channels once. Review finished shorts.
          </h1>
          <p className="text-sm leading-relaxed text-zinc-400">
            AutoClipper monitors your channels, analyzes hooks and energy spikes, reframes
            vertical 9:16 clips around the active speaker, burns animated subtitles, mixes
            mood-matched music and SFX, and queues everything for your approval.
          </p>

          <div className="space-y-3 pt-2">
            {[
              { icon: YoutubeIcon, text: "Official YouTube RSS / Data API monitoring & OAuth Shorts upload" },
              { icon: Wand2, text: "FFmpeg + OpenCV face-tracked 1080×1920 edits & ducked audio" },
              { icon: ShieldCheck, text: "Zero auto-publishing — nothing goes live until you approve" },
            ].map((item, i) => (
              <div key={i} className="flex items-center gap-3 text-xs text-zinc-300">
                <span className="flex h-7 w-7 items-center justify-center rounded-md border border-white/[0.08] bg-zinc-900">
                  <item.icon className="h-3.5 w-3.5 text-emerald-400" />
                </span>
                {item.text}
              </div>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-2 text-[11px] text-zinc-500">
          <Lock className="h-3.5 w-3.5" />
          Self-hosted • Encrypted OAuth tokens • Explicit creator approval workflow
        </div>
      </div>

      {/* Right auth card */}
      <div className="flex items-center justify-center p-6 sm:p-12">
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35 }}
          className="w-full max-w-sm space-y-6"
        >
          <div className="space-y-1.5">
            <h2 className="text-xl font-semibold tracking-tight text-zinc-100">
              {mode === "register" ? "Create your workspace" : "Sign in to AutoClipper"}
            </h2>
            <p className="text-xs text-zinc-500">
              {mode === "register"
                ? "Start monitoring channels and producing vertical shorts."
                : "Welcome back. Your background pipeline is ready."}
            </p>
          </div>

          <div className="grid grid-cols-2 gap-1 rounded-lg bg-zinc-900 p-1">
            <button
              type="button"
              onClick={() => { setMode("register"); setError(""); }}
              className={`rounded-md py-1.5 text-xs font-medium transition ${
                mode === "register" ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
              }`}
            >
              Create Account
            </button>
            <button
              type="button"
              onClick={() => { setMode("login"); setError(""); }}
              className={`rounded-md py-1.5 text-xs font-medium transition ${
                mode === "login" ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
              }`}
            >
              Sign In
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-zinc-300">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Aarav Sharma"
                  className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2.5 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500/50 focus:outline-none"
                />
              </div>
            )}

            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@studio.com"
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2.5 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500/50 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">Password</label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 8 characters"
                className="w-full rounded-lg border border-white/[0.1] bg-zinc-950 px-3 py-2.5 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500/50 focus:outline-none"
              />
            </div>

            {error && (
              <div className="rounded-lg border border-rose-500/20 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-zinc-100 py-2.5 text-sm font-semibold text-zinc-950 transition hover:bg-white disabled:opacity-50"
            >
              {submitting
                ? "Please wait..."
                : mode === "register"
                  ? "Launch Studio"
                  : "Sign In"}
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>
        </motion.div>
      </div>
    </div>
  );
}
