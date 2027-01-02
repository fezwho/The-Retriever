import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import ask, codeindex
from app.db import SessionLocal
from app.deps import get_session
from app.models import Job, Repo
from app.schemas import AskRequest, RepoCreate, RepoOut, SearchRequest

router = APIRouter(prefix="/repos", tags=["repos"])


@router.post("", response_model=RepoOut, status_code=201)
async def register_repo(body: RepoCreate, response: Response, session: AsyncSession = Depends(get_session)):
    owner, name = body.url.removeprefix("https://github.com/").split("/")
    # Insert-or-find, then lock the row: two requests for one repo take turns instead of both queueing an ingest.
    created = await session.scalar(
        insert(Repo)
        .values(url=body.url, owner=owner, name=name, status="queued", stats={})
        .on_conflict_do_nothing(index_elements=[Repo.url])
        .returning(Repo.id)
    )
    repo = await session.scalar(select(Repo).where(Repo.url == body.url).with_for_update())
    if created is None:
        response.status_code = 200
        current = await session.get(Job, repo.job_id) if repo.job_id else None
        if current and current.status in ("queued", "running"):
            return repo  # an ingest is already on its way; two at once would share one clone folder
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


@router.post("/{repo_id}/ask")
async def ask_repo(repo_id: uuid.UUID, body: AskRequest):
    """Streams server-sent events: sources, provider, token, citations, done. Or error."""
    async with SessionLocal() as session:  # closed before streaming: an answer must not hold a connection
        repo = await session.get(Repo, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="repo not found")
    if repo.status != "ready":
        raise HTTPException(status_code=409, detail="repository is not indexed yet")

    async def events():
        async for event, data in ask.answer(str(repo.id), repo.url, repo.stats.get("commit"), body.question):
            yield f"event: {event}\ndata: {json.dumps(data)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
