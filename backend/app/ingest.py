import asyncio
import logging
import os
import shutil
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import update

from app import codeindex
from app.config import settings
from app.db import SessionLocal
from app.embedding import chunk_text, embed_dense, embed_sparse
from app.models import Repo
from app.repo_walk import chunk_repo

log = logging.getLogger("ingest")
BATCH, MAX_CLONE_MB = 64, 300


def _force_remove(func, path, _exc):  # Windows marks .git files read-only, so rmtree needs this
    os.chmod(path, stat.S_IWRITE)
    func(path)


async def _clone(url: str, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest, onexc=_force_remove)
    dest.parent.mkdir(parents=True, exist_ok=True)
    proc = await asyncio.create_subprocess_exec(  # an argument list, never a shell string
        "git", "clone", "--depth", "1", "--single-branch", url, str(dest),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"},
    )
    try:
        _, err = await asyncio.wait_for(proc.communicate(), timeout=180)
    except asyncio.TimeoutError:
        raise RuntimeError("git clone timed out")
    finally:
        if proc.returncode is None:  # timed out, or this job was cancelled: don't leave git writing to dest
            proc.kill()
    if proc.returncode != 0:
        raise RuntimeError(f"git clone failed: {err.decode(errors='replace')[-300:]}")
    size_mb = sum(f.stat().st_size for f in dest.rglob("*") if f.is_file()) / 1e6
    if size_mb > MAX_CLONE_MB:
        shutil.rmtree(dest, onexc=_force_remove)
        raise RuntimeError(f"repository too large ({size_mb:.0f} MB)")


async def ingest_repo(payload: dict, report) -> dict:
    repo_id = payload["repo_id"]

    async def mark(**values) -> None:
        async with SessionLocal() as s:
            await s.execute(update(Repo).where(Repo.id == uuid.UUID(repo_id)).values(**values))
            await s.commit()

    try:
        await mark(status="indexing", error=None)
        dest = Path(settings.repos_dir) / repo_id
        await report(5)
        await _clone(payload["url"], dest)
        await report(15)
        chunks, stats = await asyncio.to_thread(chunk_repo, dest)
        if not chunks:
            raise RuntimeError("no indexable files found")
        await codeindex.ensure_collection()
        index = codeindex.RepoIndex(repo_id)
        await index.delete()  # re-indexing replaces the old version
        texts = [chunk_text(c) for c in chunks]
        for i in range(0, len(chunks), BATCH):
            dense = await asyncio.to_thread(embed_dense, texts[i : i + BATCH])
            sparse = await asyncio.to_thread(embed_sparse, texts[i : i + BATCH])
            await index.upsert(chunks[i : i + BATCH], dense, sparse)
            await report(15 + int(84 * min(i + BATCH, len(chunks)) / len(chunks)))
        await mark(status="ready", stats=stats, indexed_at=datetime.now(timezone.utc))
        return stats
    except Exception as exc:
        await mark(status="failed", error=str(exc)[:500])
        raise