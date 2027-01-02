"""Read-only access to the files of an indexed repo, for the explorer."""

import asyncio
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.deps import get_session
from app.models import Repo, RepoFile
from app.repo_walk import chunk_file, clean_source, language_of
from app.schemas import FileContent, FileEntry, Symbol

router = APIRouter(prefix="/repos/{repo_id}/files", tags=["files"])


async def ready_repo(repo_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> Repo:
    repo = await session.get(Repo, repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="repo not found")
    if repo.status != "ready":  # an ingest replaces the clone, so its files are not stable
        raise HTTPException(status_code=409, detail="repository is not indexed yet")
    return repo


@router.get("", response_model=list[FileEntry])
async def list_files(repo: Repo = Depends(ready_repo), session: AsyncSession = Depends(get_session)):
    paths = await session.scalars(select(RepoFile.path).where(RepoFile.repo_id == repo.id).order_by(RepoFile.path))
    return [FileEntry(path=p, language=language_of(p)) for p in paths]


def read_indexed(root: Path, path: str) -> bytes:
    full = root / path
    if full.is_symlink() or not full.resolve().is_relative_to(root.resolve()):
        raise FileNotFoundError(path)
    return full.read_bytes()


@router.get("/content", response_model=FileContent)
async def read_file(
    path: str = Query(min_length=1, max_length=1000),
    repo: Repo = Depends(ready_repo),
    session: AsyncSession = Depends(get_session),
):
    # Only a path recorded by the index is ever opened, so a request cannot reach .env, .git or a parent folder.
    if await session.get(RepoFile, (repo.id, path)) is None:
        raise HTTPException(status_code=404, detail="file not found in the index")
    try:
        data = await asyncio.to_thread(read_indexed, Path(settings.repos_dir) / str(repo.id), path)
    except OSError:
        raise HTTPException(status_code=404, detail="file is no longer on disk") from None
    text, _ = clean_source(data)  # the same redaction as the index: the viewer must not show a secret either
    chunks = await asyncio.to_thread(chunk_file, path, text)
    named = {c.symbol: c for c in reversed(chunks) if c.symbol and not c.symbol.startswith("<")}
    symbols = [
        Symbol(name=c.symbol, kind=c.kind, start_line=c.start_line)
        for c in sorted(named.values(), key=lambda c: c.start_line)
    ]
    return FileContent(path=path, language=language_of(path), content=text, symbols=symbols)
