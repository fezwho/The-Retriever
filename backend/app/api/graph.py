"""The import graph of an indexed repo."""

import asyncio
from collections import OrderedDict
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.files import read_indexed, ready_repo
from app.chunking import LANGS
from app.config import settings
from app.deps import get_session
from app.imports import import_graph
from app.models import Repo, RepoFile
from app.repo_walk import clean_source, language_of
from app.schemas import FileEntry, Graph

router = APIRouter(prefix="/repos/{repo_id}/graph", tags=["graph"])

# Reading the clone again is cheap (0.1 s for 60 files), so the graph is cached here instead of stored in a table.
_cache: OrderedDict[tuple, Graph] = OrderedDict()
CACHED_REPOS = 16


def _build(root: Path, paths: list[str]) -> Graph:
    files = {}
    for path in paths:
        try:
            files[path] = clean_source(read_indexed(root, path))[0]
        except OSError:
            continue  # gone from disk: the rest of the graph is still right
    return Graph(files=[FileEntry(path=p, language=language_of(p)) for p in files], imports=import_graph(files))


@router.get("", response_model=Graph)
async def get_graph(repo: Repo = Depends(ready_repo), session: AsyncSession = Depends(get_session)):
    key = (repo.id, repo.indexed_at)
    if key not in _cache:
        paths = await session.scalars(select(RepoFile.path).where(RepoFile.repo_id == repo.id).order_by(RepoFile.path))
        code = [p for p in paths if language_of(p) in LANGS]
        _cache[key] = await asyncio.to_thread(_build, Path(settings.repos_dir) / str(repo.id), code)
        while len(_cache) > CACHED_REPOS:
            _cache.popitem(last=False)
    return _cache[key]
