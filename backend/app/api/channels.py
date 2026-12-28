from __future__ import annotations

import hashlib
import shutil
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.schema import Channel, SourceVideo, User
from app.schemas.api import (
    ChannelCreateRequest,
    ChannelResponse,
    ChannelUpdateRequest,
    ImportUrlRequest,
    JobResponse,
    SourceVideoResponse,
)
from app.services.job_queue import enqueue_job
from app.services.transcriber import parse_plain_or_srt_transcript
from app.services.video_editor import probe_video
from app.services.youtube_monitor import resolve_youtube_channel

router = APIRouter(prefix="/api/channels", tags=["channels"])


@router.get("", response_model=list[ChannelResponse])
def list_channels(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(Channel)
        .filter(Channel.user_id == user.id)
        .order_by(Channel.created_at.desc())
        .all()
    )


@router.post("", response_model=ChannelResponse, status_code=status.HTTP_201_CREATED)
async def add_channel(
    payload: ChannelCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.authorized_confirmed:
        raise HTTPException(
            status_code=400,
            detail="Please confirm you own or have permission to repurpose content from this channel.",
        )
    resolved = await resolve_youtube_channel(payload.channel_url)
    yt_id = resolved["youtube_channel_id"]
    existing = (
        db.query(Channel)
        .filter(Channel.user_id == user.id, Channel.youtube_channel_id == yt_id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="This channel is already connected.")

    ch = Channel(
        user_id=user.id,
        name=resolved["name"],
        channel_url=resolved["channel_url"],
        youtube_channel_id=yt_id,
        handle=resolved.get("handle", ""),
        thumbnail_url=resolved.get("thumbnail_url", ""),
        description=resolved.get("description", ""),
        authorized_confirmed=True,
        is_monitoring=payload.is_monitoring,
        poll_interval_minutes=payload.poll_interval_minutes,
        last_error="" if not yt_id.startswith("unresolved:") else "Could not automatically resolve UC... channel ID. Configure YOUTUBE_API_KEY or paste the /channel/UC... URL.",
    )
    db.add(ch)
    db.commit()
    db.refresh(ch)

    if not yt_id.startswith("unresolved:"):
        enqueue_job(db, user.id, "channel_sync", ch.id)
    return ch


@router.patch("/{channel_id}", response_model=ChannelResponse)
def update_channel(
    channel_id: str,
    payload: ChannelUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ch = db.query(Channel).filter(Channel.id == channel_id, Channel.user_id == user.id).first()
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found.")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(ch, k, v)
    db.commit()
    db.refresh(ch)
    return ch


@router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_channel(
    channel_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ch = db.query(Channel).filter(Channel.id == channel_id, Channel.user_id == user.id).first()
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found.")
    db.delete(ch)
    db.commit()


@router.post("/{channel_id}/sync", response_model=JobResponse)
def sync_channel_now(
    channel_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ch = db.query(Channel).filter(Channel.id == channel_id, Channel.user_id == user.id).first()
    if not ch:
        raise HTTPException(status_code=404, detail="Channel not found.")
    return enqueue_job(db, user.id, "channel_sync", ch.id)


@router.get("/videos", response_model=list[SourceVideoResponse])
def list_source_videos(
    channel_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(SourceVideo).filter(SourceVideo.user_id == user.id)
    if channel_id:
        q = q.filter(SourceVideo.channel_id == channel_id)
    return q.order_by(SourceVideo.created_at.desc()).limit(100).all()


@router.post("/videos/upload", response_model=dict, status_code=status.HTTP_201_CREATED)
async def upload_authorized_video(
    file: UploadFile = File(...),
    title: str = Form(...),
    channel_id: str = Form(default=""),
    source_video_id: str = Form(default=""),
    language: str = Form(default="auto"),
    transcript_text: str = Form(default=""),
    authorized_confirmed: bool = Form(default=True),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Upload an authorized MP4/MOV/MKV/WEBM video file (or attach media to a discovered YouTube upload)
    and immediately queue the full AI viral moment detection & automated editing pipeline.
    """
    if not authorized_confirmed:
        raise HTTPException(status_code=400, detail="Confirm authorization before uploading media.")

    ext = Path(file.filename or "video.mp4").suffix.lower() or ".mp4"
    if ext not in (".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"):
        raise HTTPException(status_code=400, detail=f"Unsupported video format: {ext}. Use MP4, MOV, MKV, or WEBM.")

    vid_uid = uuid.uuid4().hex
    dest_path = settings.storage_path / "sources" / f"{vid_uid}{ext}"
    hasher = hashlib.sha256()
    with dest_path.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            hasher.update(chunk)
            out.write(chunk)
    content_hash = hasher.hexdigest()

    try:
        meta = probe_video(dest_path)
    except Exception as exc:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Invalid or unreadable video file: {exc}")

    parsed_transcript = parse_plain_or_srt_transcript(transcript_text, meta["duration"]) if transcript_text.strip() else []

    if source_video_id:
        sv = db.query(SourceVideo).filter(SourceVideo.id == source_video_id, SourceVideo.user_id == user.id).first()
        if not sv:
            dest_path.unlink(missing_ok=True)
            raise HTTPException(status_code=404, detail="Source video record not found.")
        sv.local_file_path = str(dest_path)
        sv.content_hash = content_hash
        sv.duration_seconds = meta["duration"]
        sv.width = meta["width"]
        sv.height = meta["height"]
        sv.fps = meta["fps"]
        sv.language = language or "auto"
        if parsed_transcript:
            sv.transcript_json = parsed_transcript
        sv.status = "queued"
        db.commit()
    else:
        # Prevent duplicate exact upload
        dup = db.query(SourceVideo).filter(SourceVideo.user_id == user.id, SourceVideo.content_hash == content_hash).first()
        if dup and dup.local_file_path and Path(dup.local_file_path).exists():
            dest_path.unlink(missing_ok=True)
            job = enqueue_job(db, user.id, "process_video", dup.id)
            return {"video": SourceVideoResponse.model_validate(dup), "job": JobResponse.model_validate(job), "deduplicated": True}

        ch_id = channel_id.strip() or None
        if ch_id:
            ch = db.query(Channel).filter(Channel.id == ch_id, Channel.user_id == user.id).first()
            ch_id = ch.id if ch else None

        sv = SourceVideo(
            user_id=user.id,
            channel_id=ch_id,
            external_id=f"upload:{content_hash[:16]}",
            content_hash=content_hash,
            source_type="upload",
            title=title.strip() or Path(file.filename or "Uploaded Video").stem,
            source_url="",
            local_file_path=str(dest_path),
            duration_seconds=meta["duration"],
            width=meta["width"],
            height=meta["height"],
            fps=meta["fps"],
            language=language or "auto",
            transcript_json=parsed_transcript,
            status="queued",
        )
        db.add(sv)
        db.commit()
        db.refresh(sv)

    job = enqueue_job(db, user.id, "process_video", sv.id, idempotency_key=f"process:{sv.id}")
    return {"video": SourceVideoResponse.model_validate(sv), "job": JobResponse.model_validate(job), "deduplicated": False}


@router.post("/videos/import-url", response_model=dict, status_code=status.HTTP_201_CREATED)
async def import_authorized_url(
    payload: ImportUrlRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Download a direct, authorized MP4/media URL (no DRM bypass) and queue processing."""
    if not payload.authorized_confirmed:
        raise HTTPException(status_code=400, detail="Confirm you are authorized to repurpose this media.")
    url = payload.url.strip()
    if any(host in url.lower() for host in ("youtube.com/watch", "youtu.be/")):
        raise HTTPException(
            status_code=400,
            detail="Direct YouTube video downloading is disabled to respect platform terms and DRM. "
                   "Add the YouTube channel for monitoring and upload your authorized source file instead.",
        )

    dest = settings.storage_path / "sources" / f"{uuid.uuid4().hex}.mp4"
    hasher = hashlib.sha256()
    try:
        async with httpx.AsyncClient(timeout=90.0, follow_redirects=True) as client:
            async with client.stream("GET", url) as resp:
                if resp.status_code != 200:
                    raise HTTPException(status_code=400, detail=f"URL returned HTTP {resp.status_code}.")
                with dest.open("wb") as out:
                    async for chunk in resp.aiter_bytes(chunk_size=1024 * 256):
                        hasher.update(chunk)
                        out.write(chunk)
        meta = probe_video(dest)
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    except Exception as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Failed to import media URL: {exc}")

    parsed_transcript = (
        parse_plain_or_srt_transcript(payload.transcript_text, meta["duration"])
        if payload.transcript_text and payload.transcript_text.strip()
        else []
    )
    sv = SourceVideo(
        user_id=user.id,
        channel_id=payload.channel_id or None,
        external_id=f"url:{hasher.hexdigest()[:16]}",
        content_hash=hasher.hexdigest(),
        source_type="authorized_url",
        title=payload.title.strip(),
        source_url=url,
        local_file_path=str(dest),
        duration_seconds=meta["duration"],
        width=meta["width"],
        height=meta["height"],
        fps=meta["fps"],
        language=payload.language or "auto",
        transcript_json=parsed_transcript,
        status="queued",
    )
    db.add(sv)
    db.commit()
    db.refresh(sv)
    job = enqueue_job(db, user.id, "process_video", sv.id, idempotency_key=f"process:{sv.id}")
    return {"video": SourceVideoResponse.model_validate(sv), "job": JobResponse.model_validate(job)}


@router.post("/videos/{video_id}/process", response_model=JobResponse)
def reprocess_video(
    video_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sv = db.query(SourceVideo).filter(SourceVideo.id == video_id, SourceVideo.user_id == user.id).first()
    if not sv:
        raise HTTPException(status_code=404, detail="Source video not found.")
    if not sv.local_file_path or not Path(sv.local_file_path).exists():
        raise HTTPException(status_code=400, detail="Attach an authorized local video file first.")
    sv.status = "queued"
    db.commit()
    return enqueue_job(db, user.id, "process_video", sv.id)
