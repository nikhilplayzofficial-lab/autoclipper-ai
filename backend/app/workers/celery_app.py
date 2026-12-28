from __future__ import annotations

from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "autoclipper",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "monitor-youtube-channels": {
            "task": "app.workers.celery_app.poll_due_channels_task",
            "schedule": 300.0,  # every 5 minutes
        }
    },
)


@celery_app.task(name="app.workers.celery_app.execute_job_task", bind=True, max_retries=3)
def execute_job_task(self, job_id: str) -> str:
    from app.services.job_queue import execute_single_job

    execute_single_job(job_id)
    return f"processed:{job_id}"


@celery_app.task(name="app.workers.celery_app.poll_due_channels_task")
def poll_due_channels_task() -> int:
    from datetime import datetime, timedelta, timezone

    from app.core.database import SessionLocal
    from app.models.schema import Channel
    from app.services.job_queue import enqueue_job

    db = SessionLocal()
    queued = 0
    try:
        now = datetime.now(timezone.utc)
        for ch in db.query(Channel).filter(Channel.is_monitoring.is_(True)).all():
            last = ch.last_checked_at
            if last is not None and last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            if last is None or (now - last) >= timedelta(minutes=max(5, ch.poll_interval_minutes)):
                if not ch.youtube_channel_id.startswith("unresolved:"):
                    enqueue_job(db, ch.user_id, "channel_sync", ch.id)
                    queued += 1
    finally:
        db.close()
    return queued
