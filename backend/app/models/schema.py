from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="owner", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    preferences: Mapped[dict] = mapped_column(
        JSON,
        default=lambda: {
            "default_subtitle_style": "viral_bold",
            "default_language": "auto",
            "min_clip_score": 55,
            "max_clips_per_video": 5,
            "auto_process_new_uploads": True,
            "default_poll_interval_minutes": 30,
            "preferred_platforms": ["youtube", "instagram"],
        },
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    channels: Mapped[list[Channel]] = relationship(back_populates="user", cascade="all, delete-orphan")
    social_accounts: Mapped[list[SocialAccount]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Channel(Base):
    __tablename__ = "channels"
    __table_args__ = (UniqueConstraint("user_id", "youtube_channel_id", name="uq_user_yt_channel"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    channel_url: Mapped[str] = mapped_column(String(500), nullable=False)
    youtube_channel_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    handle: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    thumbnail_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    authorized_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_monitoring: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    poll_interval_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    videos_discovered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    user: Mapped[User] = relationship(back_populates="channels")
    videos: Mapped[list[SourceVideo]] = relationship(back_populates="channel", cascade="all, delete-orphan")


class SourceVideo(Base):
    __tablename__ = "source_videos"
    __table_args__ = (UniqueConstraint("user_id", "external_id", name="uq_user_source_external_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    channel_id: Mapped[str | None] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"), nullable=True)
    external_id: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), default="", index=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="youtube_rss", nullable=False)  # youtube_rss | youtube_api | upload | authorized_url
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    thumbnail_url: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    local_file_path: Mapped[str] = mapped_column(String(700), default="", nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    width: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    language: Mapped[str] = mapped_column(String(32), default="auto", nullable=False)
    transcript_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(
        String(40),
        default="discovered",
        index=True,
        nullable=False,
    )  # discovered | awaiting_source | queued | analyzing | editing | completed | failed
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    channel: Mapped[Channel | None] = relationship(back_populates="videos")
    clips: Mapped[list[Clip]] = relationship(back_populates="source_video", cascade="all, delete-orphan")


class AudioAsset(Base):
    __tablename__ = "audio_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(24), nullable=False)  # music | sfx
    mood: Mapped[str] = mapped_column(String(40), nullable=False)  # aura | funny | emotional | motivational | storytelling | energetic | neutral
    file_path: Mapped[str] = mapped_column(String(600), nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    bpm: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    license_info: Mapped[str] = mapped_column(String(200), default="Generated royalty-free procedural audio (CC0)", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class Clip(Base):
    __tablename__ = "clips"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    source_video_id: Mapped[str] = mapped_column(ForeignKey("source_videos.id", ondelete="CASCADE"), index=True, nullable=False)
    channel_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    source_title: Mapped[str] = mapped_column(String(400), default="", nullable=False)

    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)

    # AI Viral Moment Analysis
    viral_score: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    score_hook: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)       # 25%
    score_engagement: Mapped[float] = mapped_column(Float, default=0.0, nullable=False) # 20%
    score_emotional: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)  # 15%
    score_storytelling: Mapped[float] = mapped_column(Float, default=0.0, nullable=False) # 15%
    score_retention: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)  # 15%
    score_quality: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)    # 10%
    analysis_engine: Mapped[str] = mapped_column(String(64), default="local_signal_engine", nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, default="", nullable=False)

    category: Mapped[str] = mapped_column(String(48), default="energetic", nullable=False)  # aura | funny | emotional | motivational | storytelling | interesting_fact | energetic
    hook_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    transcript_excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Editing configuration
    subtitle_style: Mapped[str] = mapped_column(String(48), default="viral_bold", nullable=False)
    music_asset_slug: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    sfx_events: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    editing_notes: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    color_grade: Mapped[str] = mapped_column(String(48), default="cinematic", nullable=False)
    music_volume: Mapped[float] = mapped_column(Float, default=0.18, nullable=False)
    enable_zoom: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    enable_subtitles: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Rendered media files
    video_path: Mapped[str] = mapped_column(String(700), default="", nullable=False)
    thumbnail_path: Mapped[str] = mapped_column(String(700), default="", nullable=False)
    subtitle_path: Mapped[str] = mapped_column(String(700), default="", nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    width: Mapped[int] = mapped_column(Integer, default=1080, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=1920, nullable=False)

    # Generated metadata
    generated_title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    youtube_title: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    instagram_caption: Mapped[str] = mapped_column(Text, default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    hashtags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    posting_category: Mapped[str] = mapped_column(String(64), default="Entertainment", nullable=False)

    # Approval workflow
    status: Mapped[str] = mapped_column(
        String(32),
        default="awaiting_approval",
        index=True,
        nullable=False,
    )  # rendering | awaiting_approval | approved | publishing | published | publish_failed | rejected | re_editing
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    source_video: Mapped[SourceVideo] = relationship(back_populates="clips")
    publications: Mapped[list[Publication]] = relationship(back_populates="clip", cascade="all, delete-orphan")


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    job_type: Mapped[str] = mapped_column(String(48), nullable=False)  # channel_sync | process_video | re_edit_clip | publish_clip
    entity_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default="queued",
        index=True,
        nullable=False,
    )  # queued | running | completed | failed | cancelled
    stage: Mapped[str] = mapped_column(String(64), default="queued", nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    result_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    next_run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    logs: Mapped[list[JobLog]] = relationship(back_populates="job", cascade="all, delete-orphan")


class JobLog(Base):
    __tablename__ = "job_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    job_id: Mapped[str] = mapped_column(ForeignKey("processing_jobs.id", ondelete="CASCADE"), index=True, nullable=False)
    level: Mapped[str] = mapped_column(String(16), default="INFO", nullable=False)
    stage: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    job: Mapped[ProcessingJob] = relationship(back_populates="logs")


class SocialAccount(Base):
    __tablename__ = "social_accounts"
    __table_args__ = (UniqueConstraint("user_id", "platform", name="uq_user_platform"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)  # youtube | instagram
    status: Mapped[str] = mapped_column(String(32), default="disconnected", nullable=False)  # connected | disconnected | expired | error
    account_id: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    account_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    account_handle: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    avatar_url: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    access_token_encrypted: Mapped[str] = mapped_column(Text, default="", nullable=False)
    refresh_token_encrypted: Mapped[str] = mapped_column(Text, default="", nullable=False)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scopes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    extra: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    last_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    user: Mapped[User] = relationship(back_populates="social_accounts")


class Publication(Base):
    __tablename__ = "publications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    clip_id: Mapped[str] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"), index=True, nullable=False)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)  # youtube | instagram
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)  # pending | uploading | published | failed | blocked_no_account
    platform_post_id: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    published_url: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    title_used: Mapped[str] = mapped_column(String(250), default="", nullable=False)
    caption_used: Mapped[str] = mapped_column(Text, default="", nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    clip: Mapped[Clip] = relationship(back_populates="publications")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(40), default="info", nullable=False)  # clip_ready | job_failed | published | channel_sync
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    link: Mapped[str] = mapped_column(String(255), default="/approval", nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
