import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import codeindex
from app.deps import get_session
from app.models import Job, Repo
from app.schemas import RepoCreate, RepoOut, SearchRequest

router = APIRouter(prefix="/repos", tags=["repos"])


@router.post("", response_model=RepoOut, status_code=201)
async def register_repo(body: RepoCreate, response: Response, session: AsyncSession = Depends(get_session)):
    owner, name = body.url.removeprefix("https://github.com/").split("/")
    repo = await session.scalar(select(Repo).where(Repo.url == body.url))
    if repo is None:
        repo = Repo(url=body.url, owner=owner, name=name)
        session.add(repo)
        await session.flush()  # assigns repo.id without committing
    else:
        response.status_code = 200  # registering again just re-indexes
    job = Job(kind="ingest_repo", payload={"repo_id": str(repo.id), "url": repo.url})
    session.add(job)
    await session.flush()
    repo.job_id, repo.status, repo.error = job.id, "queued", None
    await session.commit()  # the repo row and its job appear together, or not at all
    return repo


@router.get("", response_model=list[RepoOut])
async def list_repos(session: AsyncSession = Depends(get_session)):
    return list(await session.scalars(select(Repo).order_by(Repo.created_at.desc())))


@router.get("/{repo_id}", response_model=RepoOut)
async def get_repo(repo_id: uuid.UUID, session: AsyncSession = Depends(get_session)):
    repo = await session.get(Repo, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="repo not found")
    return repo


@router.post("/{repo_id}/search")
async def search_repo(repo_id: uuid.UUID, body: SearchRequest, session: AsyncSession = Depends(get_session)):
    repo = await session.get(Repo, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="repo not found")
    if repo.status != "ready":
        raise HTTPException(status_code=409, detail="repository is not indexed yet")
    return await codeindex.RepoIndex(str(repo.id)).search(body.query, body.mode, body.k)
