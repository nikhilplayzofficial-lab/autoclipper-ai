from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.ws_manager import ws_manager
from app.models.schema import (
    Channel,
    Clip,
    JobLog,
    Notification,
    ProcessingJob,
    Publication,
    SocialAccount,
    SourceVideo,
    User,
)
from app.services.ai_analyzer import analyze_video_moments
from app.services.audio_library import get_asset_path
from app.services.metadata_gen import generate_clip_metadata
from app.services.social_oauth import publish_to_instagram_reels, publish_to_youtube_shorts
from app.services.storage import upload_to_object_storage_if_configured
from app.services.transcriber import transcribe_video
from app.services.video_editor import probe_video, render_short_clip
from app.services.youtube_monitor import fetch_latest_channel_videos

logger = logging.getLogger(__name__)


def _log(db: Session, job: ProcessingJob, stage: str, message: str, progress: int | None = None, level: str = "INFO") -> None:
    entry = JobLog(job_id=job.id, level=level, stage=stage, message=message)
    db.add(entry)
    job.stage = stage
    if progress is not None:
        job.progress = max(0, min(100, int(progress)))
    db.commit()
    ws_manager.emit_sync(
        job.user_id,
        "job_update",
        {
            "job_id": job.id,
            "job_type": job.job_type,
            "entity_id": job.entity_id,
            "status": job.status,
            "stage": job.stage,
            "progress": job.progress,
            "message": message,
            "level": level,
        },
    )


def _notify(db: Session, user_id: str, kind: str, title: str, message: str, link: str = "/approval") -> None:
    notif = Notification(user_id=user_id, kind=kind, title=title, message=message, link=link)
    db.add(notif)
    db.commit()
    ws_manager.emit_sync(
        user_id,
        "notification",
        {"id": notif.id, "kind": kind, "title": title, "message": message, "link": link},
    )


def run_channel_sync_job(db: Session, job: ProcessingJob) -> Dict[str, Any]:
    channel = db.query(Channel).filter(Channel.id == job.entity_id).first()
    if not channel:
        raise RuntimeError("Channel not found.")
    _log(db, job, "discovering", f"Checking latest uploads for {channel.name}...", 20)
    result = asyncio.run(fetch_latest_channel_videos(channel.youtube_channel_id, max_results=10))
    channel.last_checked_at = datetime.now(timezone.utc)
    if result.get("error"):
        channel.last_error = result["error"]
        db.commit()
        raise RuntimeError(result["error"])

    channel.last_error = ""
    if result.get("channel_name") and (not channel.name or channel.name.startswith("UC") or channel.name.startswith("@")):
        channel.name = result["channel_name"]

    new_count = 0
    for item in result.get("videos", []):
        exists = (
            db.query(SourceVideo)
            .filter(SourceVideo.user_id == channel.user_id, SourceVideo.external_id == item["external_id"])
            .first()
        )
        if exists:
            continue
        sv = SourceVideo(
            user_id=channel.user_id,
            channel_id=channel.id,
            external_id=item["external_id"],
            source_type=item["source_type"],
            title=item["title"],
            description=item["description"],
            source_url=item["source_url"],
            thumbnail_url=item["thumbnail_url"],
            status="awaiting_source",
            published_at=item["published_at"],
        )
        db.add(sv)
        new_count += 1

    channel.videos_discovered = db.query(SourceVideo).filter(SourceVideo.channel_id == channel.id).count()
    db.commit()
    _log(
        db,
        job,
        "completed",
        f"Sync complete: {new_count} new upload(s) discovered ({channel.videos_discovered} total tracked). "
        "Upload authorized source files to process clips without bypassing platform protections.",
        100,
    )
    if new_count > 0:
        _notify(
            db,
            channel.user_id,
            "channel_sync",
            f"{new_count} new video(s) from {channel.name}",
            "Latest uploads discovered via authorized YouTube feed. Attach authorized source media to run AI clipping.",
            "/channels",
        )
    return {"new_videos": new_count, "total_tracked": channel.videos_discovered}


def run_process_video_job(db: Session, job: ProcessingJob) -> Dict[str, Any]:
    sv = db.query(SourceVideo).filter(SourceVideo.id == job.entity_id).first()
    if not sv:
        raise RuntimeError("Source video not found.")
    user = db.query(User).filter(User.id == sv.user_id).first()
    prefs = user.preferences if user else {}

    src_path = Path(sv.local_file_path) if sv.local_file_path else None
    if not src_path or not src_path.exists():
        sv.status = "awaiting_source"
        db.commit()
        raise RuntimeError("No local authorized video file attached for this source video.")

    channel_name = sv.channel.name if sv.channel else "Authorized Upload"
    sv.status = "analyzing"
    db.commit()

    _log(db, job, "probing", f"Inspecting video stream for '{sv.title}'...", 10)
    meta = probe_video(src_path)
    sv.duration_seconds = meta["duration"]
    sv.width = meta["width"]
    sv.height = meta["height"]
    sv.fps = meta["fps"]
    db.commit()

    if sv.duration_seconds < 4.0:
        raise RuntimeError("Source video is too short (< 4 seconds) to extract short-form clips.")

    _log(db, job, "transcribing", f"Running speech transcription (lang={sv.language})...", 22)
    segments, stt_engine = transcribe_video(
        src_path,
        total_duration=sv.duration_seconds,
        language=sv.language or prefs.get("default_language", "auto"),
        existing_transcript=sv.transcript_json if sv.transcript_json else None,
    )
    if segments and not sv.transcript_json:
        sv.transcript_json = segments
        db.commit()
    _log(db, job, "transcribing", f"Transcription engine: {stt_engine} ({len(segments)} segment(s)).", 34)

    _log(db, job, "analyzing", "Analyzing hooks, energy spikes, scene cuts, faces, and viral moments...", 46)
    min_score = float(prefs.get("min_clip_score", settings.min_clip_score))
    max_clips = int(prefs.get("max_clips_per_video", settings.max_clips_per_video))
    detected = analyze_video_moments(
        video_path=src_path,
        video_title=sv.title,
        duration=sv.duration_seconds,
        segments=segments,
        max_clips=max_clips,
        min_score=min_score,
    )
    if not detected:
        raise RuntimeError("No viable clip segments found above minimum quality threshold.")

    sv.status = "editing"
    db.commit()
    _log(db, job, "editing", f"Detected {len(detected)} high-potential clip(s). Starting automated 9:16 editing...", 55)

    created_clip_ids: List[str] = []
    for idx, cand in enumerate(detected):
        pct = 55 + int((idx / max(1, len(detected))) * 40)
        _log(
            db,
            job,
            "editing",
            f"Rendering clip {idx + 1}/{len(detected)} [{cand['category'].upper()}, score {cand['viral_score']}/100]...",
            pct,
        )
        metadata = generate_clip_metadata(
            source_title=sv.title,
            channel_name=channel_name,
            category=cand["category"],
            hook_text=cand["hook_text"],
            transcript_excerpt=cand["transcript_excerpt"],
            viral_score=cand["viral_score"],
        )
        clip = Clip(
            user_id=sv.user_id,
            source_video_id=sv.id,
            channel_name=channel_name,
            source_title=sv.title,
            start_seconds=cand["start_seconds"],
            end_seconds=cand["end_seconds"],
            duration_seconds=cand["duration_seconds"],
            viral_score=cand["viral_score"],
            score_hook=cand["score_hook"],
            score_engagement=cand["score_engagement"],
            score_emotional=cand["score_emotional"],
            score_storytelling=cand["score_storytelling"],
            score_retention=cand["score_retention"],
            score_quality=cand["score_quality"],
            analysis_engine=cand["analysis_engine"],
            reasoning=cand["reasoning"],
            category=cand["category"],
            hook_text=cand["hook_text"],
            transcript_excerpt=cand["transcript_excerpt"],
            subtitle_style=cand["subtitle_style"],
            music_asset_slug=cand["music_asset_slug"],
            sfx_events=cand["sfx_events"],
            color_grade=cand["color_grade"],
            music_volume=0.18,
            enable_zoom=True,
            enable_subtitles=True,
            generated_title=metadata["generated_title"],
            youtube_title=metadata["youtube_title"],
            instagram_caption=metadata["instagram_caption"],
            description=metadata["description"],
            hashtags=metadata["hashtags"],
            posting_category=metadata["posting_category"],
            status="rendering",
        )
        db.add(clip)
        db.commit()
        db.refresh(clip)

        music_path = get_asset_path(db, clip.music_asset_slug)
        sfx_tracks = []
        for sfx_ev in clip.sfx_events:
            sp = get_asset_path(db, sfx_ev["slug"])
            if sp:
                sfx_tracks.append(
                    {"path": sp, "offset_seconds": sfx_ev["offset_seconds"], "volume": sfx_ev.get("volume", 0.35)}
                )

        out_vid = settings.storage_path / "clips" / f"{clip.id}.mp4"
        out_thumb = settings.storage_path / "thumbnails" / f"{clip.id}.jpg"
        out_ass = settings.storage_path / "subtitles" / f"{clip.id}.ass"

        render_info = render_short_clip(
            source_path=src_path,
            output_video_path=out_vid,
            output_thumb_path=out_thumb,
            output_ass_path=out_ass,
            start_seconds=clip.start_seconds,
            end_seconds=clip.end_seconds,
            segments=segments,
            subtitle_style=clip.subtitle_style,
            color_grade=clip.color_grade,
            music_path=music_path,
            music_volume=clip.music_volume,
            sfx_tracks=sfx_tracks,
            enable_zoom=clip.enable_zoom,
            enable_subtitles=clip.enable_subtitles,
            hook_banner=clip.hook_text if clip.hook_text and not clip.hook_text.startswith("Highlight at") else "",
        )
        clip.video_path = str(out_vid)
        clip.thumbnail_path = str(out_thumb)
        clip.subtitle_path = str(out_ass)
        clip.file_size_bytes = render_info["file_size_bytes"]
        clip.width = render_info["width"]
        clip.height = render_info["height"]
        clip.editing_notes = {**render_info, "stt_engine": stt_engine}
        clip.status = "awaiting_approval"
        db.commit()
        created_clip_ids.append(clip.id)

        ws_manager.emit_sync(
            sv.user_id,
            "clip_ready",
            {"clip_id": clip.id, "title": clip.generated_title, "viral_score": clip.viral_score},
        )

    sv.status = "completed"
    db.commit()
    _log(db, job, "completed", f"Generated {len(created_clip_ids)} edited 9:16 short(s) ready for approval.", 100)
    _notify(
        db,
        sv.user_id,
        "clip_ready",
        f"{len(created_clip_ids)} clip(s) ready for review",
        f"AI finished editing clips from '{sv.title}'. Open Approval Center to review and publish.",
        "/approval",
    )
    return {"clip_ids": created_clip_ids, "count": len(created_clip_ids), "stt_engine": stt_engine}


def run_re_edit_clip_job(db: Session, job: ProcessingJob) -> Dict[str, Any]:
    clip = db.query(Clip).filter(Clip.id == job.entity_id).first()
    if not clip:
        raise RuntimeError("Clip not found.")
    sv = db.query(SourceVideo).filter(SourceVideo.id == clip.source_video_id).first()
    if not sv or not sv.local_file_path or not Path(sv.local_file_path).exists():
        raise RuntimeError("Original source video file missing; cannot re-edit.")

    _log(db, job, "re_editing", f"Re-rendering '{clip.generated_title}' with updated edit settings...", 30)
    clip.status = "re_editing"
    db.commit()

    music_path = get_asset_path(db, clip.music_asset_slug)
    sfx_tracks = []
    for sfx_ev in clip.sfx_events or []:
        sp = get_asset_path(db, sfx_ev["slug"])
        if sp:
            sfx_tracks.append(
                {"path": sp, "offset_seconds": sfx_ev["offset_seconds"], "volume": sfx_ev.get("volume", 0.35)}
            )

    out_vid = settings.storage_path / "clips" / f"{clip.id}.mp4"
    out_thumb = settings.storage_path / "thumbnails" / f"{clip.id}.jpg"
    out_ass = settings.storage_path / "subtitles" / f"{clip.id}.ass"

    render_info = render_short_clip(
        source_path=Path(sv.local_file_path),
        output_video_path=out_vid,
        output_thumb_path=out_thumb,
        output_ass_path=out_ass,
        start_seconds=clip.start_seconds,
        end_seconds=clip.end_seconds,
        segments=sv.transcript_json or [],
        subtitle_style=clip.subtitle_style,
        color_grade=clip.color_grade,
        music_path=music_path,
        music_volume=clip.music_volume,
        sfx_tracks=sfx_tracks,
        enable_zoom=clip.enable_zoom,
        enable_subtitles=clip.enable_subtitles,
        hook_banner=clip.hook_text if clip.hook_text and not clip.hook_text.startswith("Highlight at") else "",
    )
    clip.duration_seconds = render_info["duration_seconds"]
    clip.file_size_bytes = render_info["file_size_bytes"]
    clip.editing_notes = {**render_info, "re_edited_at": datetime.now(timezone.utc).isoformat()}
    clip.status = "awaiting_approval"
    db.commit()

    _log(db, job, "completed", "Re-edit completed and sent back to Approval Center.", 100)
    ws_manager.emit_sync(clip.user_id, "clip_ready", {"clip_id": clip.id, "title": clip.generated_title, "re_edited": True})
    return {"clip_id": clip.id, "file_size_bytes": clip.file_size_bytes}


def run_publish_clip_job(db: Session, job: ProcessingJob) -> Dict[str, Any]:
    clip = db.query(Clip).filter(Clip.id == job.entity_id).first()
    if not clip:
        raise RuntimeError("Clip not found.")
    platforms: List[str] = job.payload.get("platforms", [])
    if not platforms:
        raise RuntimeError("No target publishing platforms selected.")

    video_path = Path(clip.video_path)
    if not video_path.exists():
        raise RuntimeError("Rendered clip file missing on disk.")

    _log(db, job, "publishing", f"Publishing approved clip to: {', '.join(platforms)}...", 25)
    results: Dict[str, Any] = {}
    any_success = False
    any_failure = False

    hashtag_line = " ".join(clip.hashtags or [])
    yt_desc = f"{clip.description}\n\n{hashtag_line}".strip()
    ig_cap = f"{clip.instagram_caption}\n\n{hashtag_line}".strip()

    for idx, platform in enumerate(platforms):
        pub = Publication(
            user_id=clip.user_id,
            clip_id=clip.id,
            platform=platform,
            status="uploading",
            title_used=clip.youtube_title if platform == "youtube" else clip.generated_title,
            caption_used=ig_cap if platform == "instagram" else yt_desc,
        )
        db.add(pub)
        db.commit()

        acct = (
            db.query(SocialAccount)
            .filter(SocialAccount.user_id == clip.user_id, SocialAccount.platform == platform, SocialAccount.status == "connected")
            .first()
        )
        if not acct:
            pub.status = "blocked_no_account"
            pub.error_message = f"{platform.title()} account is not connected. Connect it via OAuth in Settings."
            db.commit()
            any_failure = True
            results[platform] = {"status": "blocked_no_account", "error": pub.error_message}
            _log(db, job, "publishing", pub.error_message, 50 + idx * 20, level="WARNING")
            continue

        try:
            if platform == "youtube":
                post_id, url = publish_to_youtube_shorts(
                    db=db,
                    acct=acct,
                    video_path=video_path,
                    title=clip.youtube_title or clip.generated_title,
                    description=yt_desc,
                    tags=clip.hashtags or [],
                )
            elif platform == "instagram":
                public_url = upload_to_object_storage_if_configured(video_path, f"clips/{clip.id}.mp4", "video/mp4")
                post_id, url = publish_to_instagram_reels(acct=acct, public_video_url=public_url, caption=ig_cap)
            else:
                raise RuntimeError(f"Unsupported platform: {platform}")

            pub.status = "published"
            pub.platform_post_id = post_id
            pub.published_url = url
            pub.published_at = datetime.now(timezone.utc)
            db.commit()
            any_success = True
            results[platform] = {"status": "published", "url": url, "post_id": post_id}
            _log(db, job, "publishing", f"Published to {platform.title()}: {url}", 65 + idx * 20)
        except Exception as exc:
            pub.status = "failed"
            pub.error_message = str(exc)
            db.commit()
            any_failure = True
            results[platform] = {"status": "failed", "error": str(exc)}
            _log(db, job, "publishing", f"{platform.title()} publish failed: {exc}", 65 + idx * 20, level="ERROR")

    if any_success:
        clip.status = "published"
        _notify(db, clip.user_id, "published", "Clip published", f"'{clip.generated_title}' published successfully.", "/published")
    elif any_failure:
        clip.status = "publish_failed"
        _notify(
            db,
            clip.user_id,
            "job_failed",
            "Publishing requires attention",
            f"Could not publish '{clip.generated_title}'. Check connected OAuth accounts in Settings.",
            "/published",
        )
    db.commit()
    _log(db, job, "completed", f"Publish workflow finished ({sum(1 for r in results.values() if r['status'] == 'published')}/{len(platforms)} succeeded).", 100)
    return results
