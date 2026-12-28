from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.schema import (
    Channel,
    Clip,
    Notification,
    ProcessingJob,
    Publication,
    SocialAccount,
    SourceVideo,
    User,
)
from app.schemas.api import NotificationResponse

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview")
def dashboard_overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    channels_count = db.query(Channel).filter(Channel.user_id == user.id).count()
    videos_monitored = db.query(SourceVideo).filter(SourceVideo.user_id == user.id).count()
    clips = db.query(Clip).filter(Clip.user_id == user.id).all()
    clips_generated = len(clips)
    awaiting_approval = sum(1 for c in clips if c.status == "awaiting_approval")
    published_count = (
        db.query(Publication)
        .filter(Publication.user_id == user.id, Publication.status == "published")
        .count()
    )
    active_jobs = (
        db.query(ProcessingJob)
        .filter(ProcessingJob.user_id == user.id, ProcessingJob.status.in_(["queued", "running"]))
        .count()
    )
    connected_social = (
        db.query(SocialAccount)
        .filter(SocialAccount.user_id == user.id, SocialAccount.status == "connected")
        .count()
    )
    recent_jobs = (
        db.query(ProcessingJob)
        .filter(ProcessingJob.user_id == user.id)
        .order_by(ProcessingJob.created_at.desc())
        .limit(8)
        .all()
    )
    avg_score = round(sum(c.viral_score for c in clips) / len(clips), 1) if clips else 0.0

    # Category & status breakdown for charts
    cat_counts = Counter(c.category for c in clips)
    status_counts = Counter(c.status for c in clips)

    return {
        "kpis": {
            "channels_connected": channels_count,
            "videos_monitored": videos_monitored,
            "clips_generated": clips_generated,
            "awaiting_approval": awaiting_approval,
            "published_videos": published_count,
            "active_jobs": active_jobs,
            "connected_social_accounts": connected_social,
            "avg_viral_score": avg_score,
        },
        "system_status": {
            "ai_provider": settings.ai_provider,
            "gemini_configured": bool(settings.gemini_api_key),
            "openai_configured": bool(settings.openai_api_key),
            "whisper_enabled": settings.whisper_enabled,
            "youtube_api_configured": bool(settings.youtube_api_key),
            "youtube_oauth_configured": settings.youtube_oauth_configured,
            "instagram_oauth_configured": settings.instagram_oauth_configured,
            "s3_configured": bool(settings.s3_bucket),
            "worker_mode": settings.worker_mode,
        },
        "category_breakdown": [
            {"category": k.replace("_", " ").title(), "key": k, "count": v}
            for k, v in cat_counts.most_common()
        ],
        "status_breakdown": [
            {"status": k.replace("_", " ").title(), "key": k, "count": v}
            for k, v in status_counts.most_common()
        ],
        "recent_jobs": [
            {
                "id": j.id,
                "job_type": j.job_type,
                "status": j.status,
                "stage": j.stage,
                "progress": j.progress,
                "error_message": j.error_message,
                "created_at": j.created_at,
            }
            for j in recent_jobs
        ],
    }


@router.get("/analytics")
def analytics_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    clips = db.query(Clip).filter(Clip.user_id == user.id).all()
    jobs = db.query(ProcessingJob).filter(ProcessingJob.user_id == user.id).all()
    pubs = db.query(Publication).filter(Publication.user_id == user.id).all()

    buckets = {"0-49": 0, "50-64": 0, "65-79": 0, "80-89": 0, "90-100": 0}
    for c in clips:
        s = c.viral_score
        if s < 50:
            buckets["0-49"] += 1
        elif s < 65:
            buckets["50-64"] += 1
        elif s < 80:
            buckets["65-79"] += 1
        elif s < 90:
            buckets["80-89"] += 1
        else:
            buckets["90-100"] += 1

    cat_map: dict[str, list[float]] = {}
    music_counts = Counter()
    for c in clips:
        cat_map.setdefault(c.category, []).append(c.viral_score)
        if c.music_asset_slug:
            music_counts[c.music_asset_slug] += 1

    avg_metrics = {}
    if clips:
        avg_metrics = {
            "hook": round(sum(c.score_hook for c in clips) / len(clips), 1),
            "engagement": round(sum(c.score_engagement for c in clips) / len(clips), 1),
            "emotional": round(sum(c.score_emotional for c in clips) / len(clips), 1),
            "storytelling": round(sum(c.score_storytelling for c in clips) / len(clips), 1),
            "retention": round(sum(c.score_retention for c in clips) / len(clips), 1),
            "quality": round(sum(c.score_quality for c in clips) / len(clips), 1),
        }

    job_status = Counter(j.status for j in jobs)
    return {
        "score_distribution": [{"range": k, "count": v} for k, v in buckets.items()],
        "category_performance": [
            {"category": k.replace("_", " ").title(), "count": len(vs), "avg_score": round(sum(vs) / len(vs), 1)}
            for k, vs in cat_map.items()
        ],
        "music_usage": [{"slug": k, "count": v} for k, v in music_counts.most_common()],
        "average_metrics": avg_metrics,
        "pipeline_funnel": [
            {"stage": "Monitored Videos", "count": db.query(SourceVideo).filter(SourceVideo.user_id == user.id).count()},
            {"stage": "Clips Generated", "count": len(clips)},
            {"stage": "Awaiting Approval", "count": sum(1 for c in clips if c.status == "awaiting_approval")},
            {"stage": "Published", "count": sum(1 for p in pubs if p.status == "published")},
        ],
        "job_stats": {
            "completed": job_status.get("completed", 0),
            "failed": job_status.get("failed", 0),
            "running": job_status.get("running", 0),
            "queued": job_status.get("queued", 0),
        },
    }


@router.get("/notifications", response_model=list[NotificationResponse])
def list_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(Notification)
        .filter(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(25)
        .all()
    )


@router.post("/notifications/read-all")
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read.is_(False)).update({"is_read": True})
    db.commit()
    return {"ok": True}
