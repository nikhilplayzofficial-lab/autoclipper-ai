from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth ---
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: str
    role: str
    preferences: dict[str, Any]
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class UpdatePreferencesRequest(BaseModel):
    default_subtitle_style: Optional[str] = None
    default_language: Optional[str] = None
    min_clip_score: Optional[int] = Field(default=None, ge=0, le=100)
    max_clips_per_video: Optional[int] = Field(default=None, ge=1, le=20)
    auto_process_new_uploads: Optional[bool] = None
    default_poll_interval_minutes: Optional[int] = Field(default=None, ge=5, le=1440)
    preferred_platforms: Optional[list[str]] = None


# --- Channels ---
class ChannelCreateRequest(BaseModel):
    channel_url: str = Field(min_length=5, max_length=500)
    poll_interval_minutes: int = Field(default=30, ge=5, le=1440)
    authorized_confirmed: bool = True
    is_monitoring: bool = True


class ChannelUpdateRequest(BaseModel):
    is_monitoring: Optional[bool] = None
    poll_interval_minutes: Optional[int] = Field(default=None, ge=5, le=1440)
    authorized_confirmed: Optional[bool] = None


class ChannelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    channel_url: str
    youtube_channel_id: str
    handle: str
    thumbnail_url: str
    description: str
    authorized_confirmed: bool
    is_monitoring: bool
    poll_interval_minutes: int
    last_checked_at: Optional[datetime]
    last_error: str
    videos_discovered: int
    created_at: datetime


# --- Source Videos ---
class SourceVideoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    channel_id: Optional[str]
    external_id: str
    source_type: str
    title: str
    description: str
    source_url: str
    thumbnail_url: str
    duration_seconds: float
    width: int
    height: int
    fps: float
    language: str
    status: str
    published_at: Optional[datetime]
    created_at: datetime


class ImportUrlRequest(BaseModel):
    url: str = Field(min_length=8, max_length=600)
    title: str = Field(min_length=1, max_length=300)
    channel_id: Optional[str] = None
    language: str = "auto"
    transcript_text: Optional[str] = None
    authorized_confirmed: bool = True


# --- Clips ---
class PublicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    clip_id: str
    platform: str
    status: str
    platform_post_id: str
    published_url: str
    title_used: str
    caption_used: str
    error_message: str
    published_at: Optional[datetime]
    created_at: datetime


class ClipResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    source_video_id: str
    channel_name: str
    source_title: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    viral_score: float
    score_hook: float
    score_engagement: float
    score_emotional: float
    score_storytelling: float
    score_retention: float
    score_quality: float
    analysis_engine: str
    reasoning: str
    category: str
    hook_text: str
    transcript_excerpt: str
    subtitle_style: str
    music_asset_slug: str
    sfx_events: list[dict[str, Any]]
    editing_notes: dict[str, Any]
    color_grade: str
    music_volume: float
    enable_zoom: bool
    enable_subtitles: bool
    file_size_bytes: int
    width: int
    height: int
    generated_title: str
    youtube_title: str
    instagram_caption: str
    description: str
    hashtags: list[str]
    posting_category: str
    status: str
    reviewed_at: Optional[datetime]
    rejection_reason: str
    created_at: datetime
    updated_at: datetime
    video_url: str = ""
    thumbnail_url: str = ""
    publications: list[PublicationResponse] = []


class ApproveClipRequest(BaseModel):
    platforms: list[str] = Field(min_length=1)  # ["youtube", "instagram"]
    generated_title: Optional[str] = None
    youtube_title: Optional[str] = None
    instagram_caption: Optional[str] = None
    description: Optional[str] = None
    hashtags: Optional[list[str]] = None


class RejectClipRequest(BaseModel):
    reason: str = ""


class ReEditClipRequest(BaseModel):
    start_seconds: Optional[float] = Field(default=None, ge=0)
    end_seconds: Optional[float] = Field(default=None, ge=1)
    subtitle_style: Optional[str] = None
    music_asset_slug: Optional[str] = None
    color_grade: Optional[str] = None
    music_volume: Optional[float] = Field(default=None, ge=0.0, le=0.6)
    enable_zoom: Optional[bool] = None
    enable_subtitles: Optional[bool] = None
    category: Optional[str] = None
    generated_title: Optional[str] = None
    youtube_title: Optional[str] = None
    instagram_caption: Optional[str] = None
    hashtags: Optional[list[str]] = None


# --- Jobs ---
class JobLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    job_id: str
    level: str
    stage: str
    message: str
    created_at: datetime


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    job_type: str
    entity_id: str
    status: str
    stage: str
    progress: int
    attempts: int
    max_attempts: int
    error_message: str
    result_summary: dict[str, Any]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime


class JobDetailResponse(JobResponse):
    logs: list[JobLogResponse] = []


# --- Social ---
class SocialAccountStatus(BaseModel):
    platform: str
    configured: bool
    status: str
    account_id: str = ""
    account_name: str = ""
    account_handle: str = ""
    avatar_url: str = ""
    scopes: list[str] = []
    last_error: str = ""
    connected_at: Optional[datetime] = None
    setup_hint: str = ""


# --- Audio Assets ---
class AudioAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    slug: str
    name: str
    asset_type: str
    mood: str
    duration_seconds: float
    bpm: int
    license_info: str
    description: str
    preview_url: str = ""


# --- Notifications ---
class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    kind: str
    title: str
    message: str
    link: str
    is_read: bool
    created_at: datetime
