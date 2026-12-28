export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const WS_BASE =
  process.env.NEXT_PUBLIC_WS_URL ||
  API_BASE.replace(/^http/, "ws");

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("autoclipper_token");
}

export function setToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) {
    localStorage.setItem("autoclipper_token", token);
  } else {
    localStorage.removeItem("autoclipper_token");
  }
}

export function mediaUrl(relativePath: string): string {
  if (!relativePath) return "";
  if (relativePath.startsWith("http")) return relativePath;
  return `${API_BASE}${relativePath}`;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });

  if (res.status === 204) {
    return undefined as T;
  }

  let data: unknown = null;
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) {
    data = await res.json();
  } else {
    data = await res.text();
  }

  if (!res.ok) {
    const detail =
      typeof data === "object" && data !== null && "detail" in data
        ? String((data as { detail: unknown }).detail)
        : `Request failed (HTTP ${res.status})`;
    throw new ApiError(res.status, detail);
  }

  return data as T;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  preferences: {
    default_subtitle_style?: string;
    default_language?: string;
    min_clip_score?: number;
    max_clips_per_video?: number;
    auto_process_new_uploads?: boolean;
    default_poll_interval_minutes?: number;
    preferred_platforms?: string[];
  };
  created_at: string;
}

export interface Channel {
  id: string;
  name: string;
  channel_url: string;
  youtube_channel_id: string;
  handle: string;
  thumbnail_url: string;
  description: string;
  authorized_confirmed: boolean;
  is_monitoring: boolean;
  poll_interval_minutes: number;
  last_checked_at: string | null;
  last_error: string;
  videos_discovered: number;
  created_at: string;
}

export interface SourceVideo {
  id: string;
  channel_id: string | null;
  external_id: string;
  source_type: string;
  title: string;
  description: string;
  source_url: string;
  thumbnail_url: string;
  duration_seconds: number;
  width: number;
  height: number;
  fps: number;
  language: string;
  status: string;
  published_at: string | null;
  created_at: string;
}

export interface Publication {
  id: string;
  clip_id: string;
  platform: string;
  status: string;
  platform_post_id: string;
  published_url: string;
  title_used: string;
  caption_used: string;
  error_message: string;
  published_at: string | null;
  created_at: string;
  clip_title?: string;
  viral_score?: number;
  category?: string;
  thumbnail_url?: string;
  video_url?: string;
}

export interface Clip {
  id: string;
  source_video_id: string;
  channel_name: string;
  source_title: string;
  start_seconds: number;
  end_seconds: number;
  duration_seconds: number;
  viral_score: number;
  score_hook: number;
  score_engagement: number;
  score_emotional: number;
  score_storytelling: number;
  score_retention: number;
  score_quality: number;
  analysis_engine: string;
  reasoning: string;
  category: string;
  hook_text: string;
  transcript_excerpt: string;
  subtitle_style: string;
  music_asset_slug: string;
  sfx_events: Array<{ slug: string; offset_seconds: number; volume: number; reason?: string }>;
  editing_notes: Record<string, unknown>;
  color_grade: string;
  music_volume: number;
  enable_zoom: boolean;
  enable_subtitles: boolean;
  file_size_bytes: number;
  width: number;
  height: number;
  generated_title: string;
  youtube_title: string;
  instagram_caption: string;
  description: string;
  hashtags: string[];
  posting_category: string;
  status: string;
  reviewed_at: string | null;
  rejection_reason: string;
  created_at: string;
  updated_at: string;
  video_url: string;
  thumbnail_url: string;
  publications: Publication[];
}

export interface ProcessingJob {
  id: string;
  job_type: string;
  entity_id: string;
  status: string;
  stage: string;
  progress: number;
  attempts: number;
  max_attempts: number;
  error_message: string;
  result_summary: Record<string, unknown>;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  logs?: Array<{
    id: string;
    job_id: string;
    level: string;
    stage: string;
    message: string;
    created_at: string;
  }>;
}

export interface SocialAccountStatus {
  platform: string;
  configured: boolean;
  status: string;
  account_id: string;
  account_name: string;
  account_handle: string;
  avatar_url: string;
  scopes: string[];
  last_error: string;
  connected_at: string | null;
  setup_hint: string;
}

export interface AudioAsset {
  id: string;
  slug: string;
  name: string;
  asset_type: "music" | "sfx";
  mood: string;
  duration_seconds: number;
  bpm: number;
  license_info: string;
  description: string;
  preview_url: string;
}

export interface NotificationItem {
  id: string;
  kind: string;
  title: string;
  message: string;
  link: string;
  is_read: boolean;
  created_at: string;
}

export function formatTime(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}:${rem.toString().padStart(2, "0")}`;
}

export function formatBytes(bytes: number): string {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let i = 0;
  let val = bytes;
  while (val >= 1024 && i < units.length - 1) {
    val /= 1024;
    i++;
  }
  return `${val.toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
}
