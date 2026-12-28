from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.schema import ProcessingJob, User
from app.schemas.api import JobDetailResponse, JobResponse
from app.services.job_queue import enqueue_job

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("", response_model=list[JobResponse])
def list_jobs(
    status: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(ProcessingJob).filter(ProcessingJob.user_id == user.id)
    if status and status != "all":
        q = q.filter(ProcessingJob.status == status)
    return q.order_by(ProcessingJob.created_at.desc()).limit(100).all()


@router.get("/{job_id}", response_model=JobDetailResponse)
def get_job_detail(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = (
        db.query(ProcessingJob)
        .options(joinedload(ProcessingJob.logs))
        .filter(ProcessingJob.id == job_id, ProcessingJob.user_id == user.id)
        .first()
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    job.logs.sort(key=lambda l: l.created_at)
    return job


@router.post("/{job_id}/retry", response_model=JobResponse)
def retry_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id, ProcessingJob.user_id == user.id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    new_job = enqueue_job(db, user.id, job.job_type, job.entity_id, payload=job.payload)
    return new_job
