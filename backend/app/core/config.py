from __future__ import annotations

import base64
import hashlib
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AutoClipper AI"
    environment: str = "development"
    secret_key: str = "autoclipper-dev-secret-change-in-production-9f8e7d6c5b4a"
    token_encryption_key: str = ""
    access_token_expire_minutes: int = 60 * 24 * 7

    database_url: str = "sqlite:///./autoclipper.db"
    redis_url: str = "redis://localhost:6379/0"
    worker_mode: str = "inprocess"  # "inprocess" | "celery"
    channel_poll_interval_minutes: int = 30
    max_job_retries: int = 3

    storage_dir: str = "./storage"
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_region: str = "us-east-1"
    public_base_url: str = "http://localhost:8000"
    frontend_url: str = "http://localhost:3000"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    whisper_enabled: bool = False
    whisper_model: str = "base"

    youtube_api_key: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/social/youtube/callback"

    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_redirect_uri: str = "http://localhost:8000/api/social/instagram/callback"
    meta_graph_version: str = "v21.0"

    min_clip_score: int = 55
    max_clips_per_video: int = 5
    clip_min_seconds: int = 12
    clip_max_seconds: int = 60

    @property
    def storage_path(self) -> Path:
        p = Path(self.storage_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        for sub in ("sources", "clips", "thumbnails", "subtitles", "audio_library", "temp"):
            (p / sub).mkdir(parents=True, exist_ok=True)
        return p

    @property
    def effective_encryption_key(self) -> bytes:
        if self.token_encryption_key:
            return self.token_encryption_key.encode("utf-8")
        digest = hashlib.sha256(self.secret_key.encode("utf-8")).digest()
        return base64.urlsafe_b64encode(digest)

    @property
    def youtube_oauth_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def instagram_oauth_configured(self) -> bool:
        return bool(self.meta_app_id and self.meta_app_secret)

    @property
    def ai_provider(self) -> str:
        if self.gemini_api_key:
            return "gemini"
        if self.openai_api_key:
            return "openai"
        return "local_signal_engine"


settings = Settings()
