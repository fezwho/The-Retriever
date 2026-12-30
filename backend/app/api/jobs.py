import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import get_session
from app.models import Job
from app.schemas import JobCreate, JobOut

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=JobOut, status_code=201)
async def create_job(body: JobCreate, session: AsyncSession = Depends(get_session)):
    job = Job(kind=body.kind, payload=body.payload)
    session.add(job)
    await session.commit()
    # await session.refresh(job)
    return job


@router.get("", response_model=list[JobOut])
async def list_jobs(limit: int = Query(20, ge=1, le=100), session: AsyncSession = Depends(get_session)):
    rows = await session.scalars(select(Job).order_by(Job.created_at.desc()).limit(limit))
    return list(rows)


@router.get("/{job_id}", response_model=JobOut)
async def get_job(job_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    job = await session.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job
