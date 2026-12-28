from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.schema import AudioAsset
from app.schemas.api import AudioAssetResponse
from app.services.subtitle_engine import list_subtitle_styles
from app.services.video_editor import COLOR_GRADE_FILTERS

router = APIRouter(tags=["assets"])


@router.get("/api/assets/audio", response_model=list[AudioAssetResponse])
def list_audio_assets(db: Session = Depends(get_db)):
    assets = db.query(AudioAsset).order_by(AudioAsset.asset_type.asc(), AudioAsset.mood.asc()).all()
    out = []
    for a in assets:
        item = AudioAssetResponse.model_validate(a)
        item.preview_url = f"/api/media/audio_library/{a.slug}.wav"
        out.append(item)
    return out


@router.get("/api/assets/options")
def list_editing_options():
    return {
        "subtitle_styles": list_subtitle_styles(),
        "color_grades": [
            {"key": k, "label": k.replace("_", " ").title()}
            for k in COLOR_GRADE_FILTERS.keys()
        ],
        "categories": [
            {"key": "aura", "label": "Aura"},
            {"key": "motivational", "label": "Motivational"},
            {"key": "funny", "label": "Funny"},
            {"key": "emotional", "label": "Emotional"},
            {"key": "storytelling", "label": "Storytelling"},
            {"key": "interesting_fact", "label": "Interesting Fact"},
            {"key": "energetic", "label": "Energetic"},
        ],
    }


@router.get("/api/media/{folder}/{filename}")
def serve_media(folder: str, filename: str):
    if folder not in ("clips", "thumbnails", "audio_library", "subtitles"):
        raise HTTPException(status_code=403, detail="Access denied.")
    # Prevent path traversal
    safe_name = Path(filename).name
    target = (settings.storage_path / folder / safe_name).resolve()
    base = (settings.storage_path / folder).resolve()
    if not str(target).startswith(str(base)) or not target.exists():
        raise HTTPException(status_code=404, detail="Media file not found.")
    media_types = {
        ".mp4": "video/mp4",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".wav": "audio/wav",
        ".ass": "text/plain; charset=utf-8",
    }
    return FileResponse(
        path=str(target),
        media_type=media_types.get(target.suffix.lower(), "application/octet-stream"),
        filename=safe_name,
    )
