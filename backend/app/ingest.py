import asyncio
import logging
import os
import shutil
import stat
import time
import uuid
from collections import defaultdict
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, insert, select, update

from app import codeindex
from app.config import settings
from app.db import SessionLocal
from app.embedding import chunk_text, embed_dense, embed_sparse
from app.models import Repo, RepoFile
from app.repo_walk import chunk_repo

log = logging.getLogger("ingest")
BATCH, MAX_CLONE_MB = 64, 300


class Timings:
    """Adds up wall-clock seconds per named step."""

    def __init__(self) -> None:
        self.seconds: dict[str, float] = defaultdict(float)

    @contextmanager
    def step(self, name: str):
        start = time.perf_counter()
        try:
            yield
        finally:
            self.seconds[name] += time.perf_counter() - start

    def rounded(self) -> dict[str, float]:
        return {name: round(s, 2) for name, s in self.seconds.items()}


def _force_remove(func, path, _exc):  # Windows marks .git files read-only, so rmtree needs this
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _prepare(dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest, onexc=_force_remove)
    dest.parent.mkdir(parents=True, exist_ok=True)


def _size_mb(dest: Path) -> float:
    return sum(f.stat().st_size for f in dest.rglob("*") if f.is_file()) / 1e6


async def _clone(url: str, dest: Path) -> None:
    # file work on thousands of files runs in threads: on the event loop it would delay lease renewals
    await asyncio.to_thread(_prepare, dest)
    proc = await asyncio.create_subprocess_exec(  # an argument list, never a shell string
        "git",
        "clone",
        "--depth",
        "1",
        "--single-branch",
        url,
        str(dest),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"},
    )
    try:
        _, err = await asyncio.wait_for(proc.communicate(), timeout=180)
    except TimeoutError:
        raise RuntimeError("git clone timed out") from None
    finally:
        if proc.returncode is None:  # timed out, or this job was cancelled: don't leave git writing to dest
            proc.kill()
    if proc.returncode != 0:
        raise RuntimeError(f"git clone failed: {err.decode(errors='replace')[-300:]}")
    size_mb = await asyncio.to_thread(_size_mb, dest)
    if size_mb > MAX_CLONE_MB:
        await asyncio.to_thread(shutil.rmtree, dest, onexc=_force_remove)
        raise RuntimeError(f"repository too large ({size_mb:.0f} MB)")


async def _commit_sha(dest: Path) -> str:
    proc = await asyncio.create_subprocess_exec(
        "git",
        "-C",
        str(dest),
        "rev-parse",
        "HEAD",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    out, _ = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError("could not read the cloned commit")
    return out.decode().strip()


async def _start_diff(repo_id: uuid.UUID, hashes: dict[str, str]) -> set[str]:
    """Returns the files already indexed with this exact content, and forgets every other file.

    Forgetting comes before any vector changes, and files are recorded again only once all vectors
    are written. So a crash in between means "index this file again", never "trust a partial file"."""
    async with SessionLocal() as s:
        rows = await s.execute(select(RepoFile.path, RepoFile.hash).where(RepoFile.repo_id == repo_id))
        known = {path: digest for path, digest in rows}
        unchanged = {path for path, digest in known.items() if hashes.get(path) == digest}
        outdated = [path for path in known if path not in unchanged]
        await s.execute(delete(RepoFile).where(RepoFile.repo_id == repo_id, RepoFile.path.in_(outdated)))
        await s.commit()
    return unchanged


async def ingest_repo(payload: dict, report) -> dict:
    repo_id = payload["repo_id"]

    async def mark(**values) -> None:
        async with SessionLocal() as s:
            await s.execute(update(Repo).where(Repo.id == uuid.UUID(repo_id)).values(**values))
            await s.commit()

    timings = Timings()
    try:
        await mark(status="indexing", error=None)
        dest = Path(settings.repos_dir) / repo_id
        await report(5)
        with timings.step("clone"):
            await _clone(payload["url"], dest)
            commit = await _commit_sha(dest)
        await report(15)
        with timings.step("chunk"):
            chunks, hashes, stats = await asyncio.to_thread(chunk_repo, dest)
        if not chunks:
            raise RuntimeError("no indexable files found")
        await codeindex.ensure_collection()
        index = codeindex.RepoIndex(repo_id)
        unchanged = await _start_diff(uuid.UUID(repo_id), hashes)
        await index.delete_except(sorted(unchanged))
        chunks = [c for c in chunks if c.path not in unchanged]
        stats |= {"files_embedded": len(hashes) - len(unchanged), "files_reused": len(unchanged)}
        # A batch is padded to its longest chunk, so batches of similar length waste far less work.
        # Longest first: a chunk too big for memory fails in the first minute, not the last.
        chunks.sort(key=lambda c: len(chunk_text(c)), reverse=True)
        texts = [chunk_text(c) for c in chunks]
        total_chars, done_chars = sum(map(len, texts)), 0
        for i in range(0, len(chunks), BATCH):
            with timings.step("dense"):
                dense = await asyncio.to_thread(embed_dense, texts[i : i + BATCH])
            with timings.step("sparse"):
                sparse = await asyncio.to_thread(embed_sparse, texts[i : i + BATCH])
            with timings.step("upsert"):
                await index.upsert(chunks[i : i + BATCH], dense, sparse)
            done_chars += sum(map(len, texts[i : i + BATCH]))  # chunks differ in cost, so progress counts text
            await report(15 + int(84 * done_chars / total_chars))
        stats |= {"commit": commit, "timings": timings.rounded()}
        log.info("indexed %s at %s: %s", payload["url"], commit[:12], stats["timings"])
        new_files = [
            {"repo_id": uuid.UUID(repo_id), "path": path, "hash": digest}
            for path, digest in hashes.items()
            if path not in unchanged
        ]
        async with SessionLocal() as s:  # the files and the status appear together, or not at all
            if new_files:
                await s.execute(insert(RepoFile), new_files)
            await s.execute(
                update(Repo)
                .where(Repo.id == uuid.UUID(repo_id))
                .values(status="ready", stats=stats, indexed_at=datetime.now(UTC))
            )
            await s.commit()
        return stats
    except Exception as exc:
        await mark(status="failed", error=str(exc)[:500])
        raise
