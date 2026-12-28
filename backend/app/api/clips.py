from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.schema import Clip, Publication, User
from app.schemas.api import (
    ApproveClipRequest,
    ClipResponse,
    PublicationResponse,
    ReEditClipRequest,
    RejectClipRequest,
)
from app.services.job_queue import enqueue_job

router = APIRouter(prefix="/api/clips", tags=["clips"])


def _serialize_clip(clip: Clip) -> ClipResponse:
    data = ClipResponse.model_validate(clip)
    if clip.video_path:
        data.video_url = f"/api/media/clips/{clip.id}.mp4"
    if clip.thumbnail_path:
        data.thumbnail_url = f"/api/media/thumbnails/{clip.id}.jpg"
    data.publications = [PublicationResponse.model_validate(p) for p in (clip.publications or [])]
    return data


@router.get("", response_model=list[ClipResponse])
def list_clips(
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Clip)
        .options(joinedload(Clip.publications))
        .filter(Clip.user_id == user.id)
    )
    if status and status != "all":
        q = q.filter(Clip.status == status)
    if category and category != "all":
        q = q.filter(Clip.category == category)
    clips = q.order_by(Clip.created_at.desc()).all()
    return [_serialize_clip(c) for c in clips]


@router.get("/published", response_model=list[dict])
def list_publications(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pubs = (
        db.query(Publication)
        .options(joinedload(Publication.clip))
        .filter(Publication.user_id == user.id)
        .order_by(Publication.created_at.desc())
        .all()
    )
    out = []
    for p in pubs:
        clip = p.clip
        out.append(
            {
                "id": p.id,
                "clip_id": p.clip_id,
                "platform": p.platform,
                "status": p.status,
                "platform_post_id": p.platform_post_id,
                "published_url": p.published_url,
                "title_used": p.title_used,
                "caption_used": p.caption_used,
                "error_message": p.error_message,
                "published_at": p.published_at,
                "created_at": p.created_at,
                "clip_title": clip.generated_title if clip else "",
                "viral_score": clip.viral_score if clip else 0,
                "category": clip.category if clip else "",
                "thumbnail_url": f"/api/media/thumbnails/{clip.id}.jpg" if clip and clip.thumbnail_path else "",
                "video_url": f"/api/media/clips/{clip.id}.mp4" if clip and clip.video_path else "",
            }
        )
    return out


@router.get("/{clip_id}", response_model=ClipResponse)
def get_clip(
    clip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip = (
        db.query(Clip)
        .options(joinedload(Clip.publications))
        .filter(Clip.id == clip_id, Clip.user_id == user.id)
        .first()
    )
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found.")
    return _serialize_clip(clip)


@router.post("/{clip_id}/approve", response_model=dict)
def approve_and_publish(
    clip_id: str,
    payload: ApproveClipRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found.")

    valid_platforms = [p for p in payload.platforms if p in ("youtube", "instagram")]
    if not valid_platforms:
        raise HTTPException(status_code=400, detail="Select at least one platform: youtube or instagram.")

    # Apply user edits before publishing
    if payload.generated_title is not None:
        clip.generated_title = payload.generated_title.strip()[:200]
    if payload.youtube_title is not None:
        clip.youtube_title = payload.youtube_title.strip()[:120]
    if payload.instagram_caption is not None:
        clip.instagram_caption = payload.instagram_caption.strip()
    if payload.description is not None:
        clip.description = payload.description.strip()
    if payload.hashtags is not None:
        clip.hashtags = [h if h.startswith("#") else f"#{h}" for h in payload.hashtags if h.strip()]

    clip.status = "publishing"
    clip.reviewed_at = datetime.now(timezone.utc)
    db.commit()

    job = enqueue_job(
        db,
        user.id,
        "publish_clip",
        clip.id,
        payload={"platforms": valid_platforms},
    )
    return {"status": "publishing", "job_id": job.id, "platforms": valid_platforms}


@router.post("/{clip_id}/reject", response_model=ClipResponse)
def reject_clip(
    clip_id: str,
    payload: RejectClipRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found.")
    clip.status = "rejected"
    clip.rejection_reason = payload.reason.strip()
    clip.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(clip)
    return _serialize_clip(clip)


@router.post("/{clip_id}/re-edit", response_model=dict)
def re_edit_clip(
    clip_id: str,
    payload: ReEditClipRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip = db.query(Clip).filter(Clip.id == clip_id, Clip.user_id == user.id).first()
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found.")

    updates = payload.model_dump(exclude_none=True)
    new_start = updates.get("start_seconds", clip.start_seconds)
    new_end = updates.get("end_seconds", clip.end_seconds)
    if new_end <= new_start + 2.0:
        raise HTTPException(status_code=400, detail="End timestamp must be at least 2 seconds after start timestamp.")

    for k, v in updates.items():
        setattr(clip, k, v)
    clip.duration_seconds = round(clip.end_seconds - clip.start_seconds, 2)
    clip.status = "re_editing"
    db.commit()

    job = enqueue_job(db, user.id, "re_edit_clip", clip.id)
    return {"status": "re_editing", "job_id": job.id, "clip_id": clip.id}
