from __future__ import annotations

import logging
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.ws_manager import ws_manager
from app.models.schema import Channel, JobLog, Notification, ProcessingJob
from app.services.pipeline import (
    run_channel_sync_job,
    run_process_video_job,
    run_publish_clip_job,
    run_re_edit_clip_job,
)

logger = logging.getLogger(__name__)

_stop_event = threading.Event()
_worker_thread: threading.Thread | None = None
_scheduler_thread: threading.Thread | None = None


def enqueue_job(
    db,
    user_id: str,
    job_type: str,
    entity_id: str,
    payload: Dict[str, Any] | None = None,
    idempotency_key: str | None = None,
) -> ProcessingJob:
    idem = idempotency_key or f"{job_type}:{entity_id}:{uuid.uuid4().hex[:10]}"
    existing = db.query(ProcessingJob).filter(ProcessingJob.idempotency_key == idem).first()
    if existing and existing.status in ("queued", "running"):
        return existing

    if existing:
        # Allow explicit re-queue by assigning fresh key
        idem = f"{idem}:{uuid.uuid4().hex[:6]}"

    job = ProcessingJob(
        user_id=user_id,
        job_type=job_type,
        entity_id=entity_id,
        idempotency_key=idem,
        payload=payload or {},
        status="queued",
        stage="queued",
        progress=0,
        max_attempts=settings.max_job_retries,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    log = JobLog(job_id=job.id, level="INFO", stage="queued", message=f"Queued {job_type} job.")
    db.add(log)
    db.commit()

    ws_manager.emit_sync(
        user_id,
        "job_update",
        {"job_id": job.id, "job_type": job_type, "entity_id": entity_id, "status": "queued", "stage": "queued", "progress": 0},
    )

    if settings.worker_mode == "celery":
        try:
            from app.workers.celery_app import execute_job_task

            execute_job_task.delay(job.id)
        except Exception as exc:
            logger.warning("Celery dispatch failed, in-process worker can pick it up: %s", exc)
    return job


def execute_single_job(job_id: str) -> None:
    db = SessionLocal()
    try:
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if not job or job.status not in ("queued", "running"):
            return
        job.status = "running"
        job.attempts += 1
        job.started_at = datetime.now(timezone.utc)
        job.error_message = ""
        db.commit()

        try:
            if job.job_type == "channel_sync":
                summary = run_channel_sync_job(db, job)
            elif job.job_type == "process_video":
                summary = run_process_video_job(db, job)
            elif job.job_type == "re_edit_clip":
                summary = run_re_edit_clip_job(db, job)
            elif job.job_type == "publish_clip":
                summary = run_publish_clip_job(db, job)
            else:
                raise RuntimeError(f"Unknown job_type: {job.job_type}")

            job.status = "completed"
            job.stage = "completed"
            job.progress = 100
            job.result_summary = summary
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            ws_manager.emit_sync(
                job.user_id,
                "job_update",
                {"job_id": job.id, "job_type": job.job_type, "entity_id": job.entity_id, "status": "completed", "stage": "completed", "progress": 100},
            )
        except Exception as exc:
            logger.exception("Job %s (%s) failed: %s", job.id, job.job_type, exc)
            db.rollback()
            job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
            if not job:
                return
            err = str(exc)[:1000]
            job.error_message = err
            db.add(JobLog(job_id=job.id, level="ERROR", stage=job.stage, message=err))
            # Retry transient jobs with exponential backoff; do not auto-retry missing source or publish auth blocks
            no_retry = any(
                hint in err.lower()
                for hint in ("not connected", "no local authorized video file", "too short", "not found")
            )
            if job.attempts < job.max_attempts and not no_retry:
                delay_s = 15 * (2 ** (job.attempts - 1))
                job.status = "queued"
                job.stage = "retry_scheduled"
                job.next_run_at = datetime.now(timezone.utc) + timedelta(seconds=delay_s)
                db.add(JobLog(job_id=job.id, level="WARNING", stage="retry_scheduled", message=f"Retrying in {delay_s}s (attempt {job.attempts}/{job.max_attempts})."))
            else:
                job.status = "failed"
                job.stage = "failed"
                job.completed_at = datetime.now(timezone.utc)
                db.add(
                    Notification(
                        user_id=job.user_id,
                        kind="job_failed",
                        title=f"Job failed: {job.job_type.replace('_', ' ').title()}",
                        message=err[:240],
                        link="/queue",
                    )
                )
            db.commit()
            ws_manager.emit_sync(
                job.user_id,
                "job_update",
                {"job_id": job.id, "job_type": job.job_type, "entity_id": job.entity_id, "status": job.status, "stage": job.stage, "progress": job.progress, "error": err},
            )
    finally:
        db.close()


def _worker_loop() -> None:
    logger.info("AutoClipper persistent background job worker started.")
    while not _stop_event.is_set():
        job_id = None
        db = SessionLocal()
        try:
            now = datetime.now(timezone.utc)
            job = (
                db.query(ProcessingJob)
                .filter(ProcessingJob.status == "queued", ProcessingJob.next_run_at <= now)
                .order_by(ProcessingJob.created_at.asc())
                .first()
            )
            if job:
                job.status = "running"
                db.commit()
                job_id = job.id
        except Exception as exc:
            logger.debug("Worker poll error: %s", exc)
        finally:
            db.close()

        if job_id:
            execute_single_job(job_id)
        else:
            time.sleep(1.5)


def _scheduler_loop() -> None:
    logger.info("AutoClipper autonomous channel monitor scheduler started.")
    while not _stop_event.is_set():
        db = SessionLocal()
        try:
            now = datetime.now(timezone.utc)
            channels = db.query(Channel).filter(Channel.is_monitoring.is_(True)).all()
            for ch in channels:
                last = ch.last_checked_at
                if last is not None and last.tzinfo is None:
                    last = last.replace(tzinfo=timezone.utc)
                due = last is None or (now - last) >= timedelta(minutes=max(5, ch.poll_interval_minutes))
                if due and not ch.youtube_channel_id.startswith("unresolved:"):
                    enqueue_job(
                        db,
                        user_id=ch.user_id,
                        job_type="channel_sync",
                        entity_id=ch.id,
                        idempotency_key=f"auto_sync:{ch.id}:{now.strftime('%Y%m%d%H%M')}",
                    )
        except Exception as exc:
            logger.debug("Scheduler error: %s", exc)
        finally:
            db.close()
        # Check every 60 seconds
        for _ in range(60):
            if _stop_event.is_set():
                break
            time.sleep(1.0)


def start_background_workers() -> None:
    global _worker_thread, _scheduler_thread
    if settings.worker_mode == "celery":
        logger.info("WORKER_MODE=celery — skipping in-process worker threads.")
        return
    _stop_event.clear()
    # Recover any jobs stranded in "running" state across server restarts
    db = SessionLocal()
    try:
        stranded = db.query(ProcessingJob).filter(ProcessingJob.status == "running").all()
        for j in stranded:
            j.status = "queued"
            j.stage = "recovered"
        if stranded:
            db.commit()
    finally:
        db.close()

    _worker_thread = threading.Thread(target=_worker_loop, name="autoclipper-worker", daemon=True)
    _scheduler_thread = threading.Thread(target=_scheduler_loop, name="autoclipper-scheduler", daemon=True)
    _worker_thread.start()
    _scheduler_thread.start()


def stop_background_workers() -> None:
    _stop_event.set()
