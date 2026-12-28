"use client";

import { motion } from "framer-motion";

interface ScoreBreakdownProps {
  hook: number;
  engagement: number;
  emotional: number;
  storytelling: number;
  retention: number;
  quality: number;
  compact?: boolean;
}

const METRICS = [
  { key: "hook", label: "Hook Strength", weight: "25%" },
  { key: "engagement", label: "Engagement", weight: "20%" },
  { key: "emotional", label: "Emotional Impact", weight: "15%" },
  { key: "storytelling", label: "Storytelling", weight: "15%" },
  { key: "retention", label: "Retention", weight: "15%" },
  { key: "quality", label: "A/V Quality", weight: "10%" },
] as const;

function barColor(value: number) {
  if (value >= 80) return "bg-emerald-400";
  if (value >= 65) return "bg-sky-400";
  if (value >= 50) return "bg-amber-400";
  return "bg-rose-400";
}

export function ScoreBreakdown(props: ScoreBreakdownProps) {
  const values: Record<string, number> = {
    hook: props.hook,
    engagement: props.engagement,
    emotional: props.emotional,
    storytelling: props.storytelling,
    retention: props.retention,
    quality: props.quality,
  };

  return (
    <div className={props.compact ? "space-y-2" : "space-y-2.5"}>
      {METRICS.map((m) => {
        const val = Math.round(values[m.key] || 0);
        return (
          <div key={m.key} className="space-y-1">
            <div className="flex items-center justify-between text-[11px]">
              <span className="text-zinc-400">
                {m.label} <span className="text-zinc-600">({m.weight})</span>
              </span>
              <span className="font-mono text-zinc-200 tabular-nums">{val}</span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-800/90">
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${Math.min(100, Math.max(0, val))}%` }}
                transition={{ duration: 0.55, ease: "easeOut" }}
                className={`h-full rounded-full ${barColor(val)}`}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
