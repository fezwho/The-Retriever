import subprocess
from pathlib import Path

import pytest
from sqlalchemy import select

from app import codeindex, ingest
from app.config import settings
from app.db import SessionLocal
from app.embedding import embed_dense
from app.ingest import ingest_repo
from app.models import Repo, RepoFile
from app.repo_walk import INDEX_VERSION


class LocalRepo:
    """A real git repository on disk, registered in the test database."""

    def __init__(self, source: Path):
        self.source = source
        self.id = None
        self.embedded: list[str] = []  # texts sent to the embedding model by the last ingest
        self.progress: list[int] = []

    def git(self, *args: str) -> str:
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        return subprocess.run(
            ["git", "-C", str(self.source), *identity, *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    def write(self, name: str, symbol: str, lines: int = 0) -> None:
        (self.source / name).write_text(f"def {symbol}(a, b):\n" + "    a = b\n" * lines + "    return a\n")

    async def ingest(self) -> Repo:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "change")
        self.embedded.clear()
        self.progress.clear()

        async def report(pct: int) -> None:
            self.progress.append(pct)

        await ingest_repo({"repo_id": str(self.id), "url": self.source.as_uri()}, report)
        return await self.row()

    async def row(self) -> Repo:
        async with SessionLocal() as s:
            return await s.get(Repo, self.id)

    async def recorded(self) -> set[str]:
        async with SessionLocal() as s:
            return set(await s.scalars(select(RepoFile.path).where(RepoFile.repo_id == self.id)))

    async def indexed(self) -> set[tuple[str, str]]:
        hits = await codeindex.RepoIndex(str(self.id)).search("a b", "dense", k=20)
        return {(h["path"], h["symbol"]) for h in hits}


@pytest.fixture
async def repo(db, tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    local = LocalRepo(source)
    local.git("init", "-q")
    for lines, (name, symbol) in enumerate([("a.py", "add"), ("b.py", "subtract"), ("c.py", "multiply")]):
        local.write(name, symbol, lines * 5)  # a.py is the shortest, c.py the longest
    monkeypatch.setattr(settings, "repos_dir", str(tmp_path / "clones"))

    def spy(texts: list[str]) -> list[list[float]]:
        local.embedded.extend(texts)
        return embed_dense(texts)

    monkeypatch.setattr(ingest, "embed_dense", spy)
    async with SessionLocal() as s:
        row = Repo(url="https://github.com/test/local", owner="test", name="local")
        s.add(row)
        await s.commit()
    local.id = row.id
    yield local
    await codeindex.RepoIndex(str(local.id)).delete()


async def test_ingest_records_commit_timings_and_progress(repo):
    saved = await repo.ingest()
    assert saved.status == "ready"
    assert saved.stats["commit"] == repo.git("rev-parse", "HEAD")
    assert set(saved.stats["timings"]) == {"clone", "chunk", "dense", "sparse", "upsert"}
    assert saved.stats["timings"]["clone"] > 0 and saved.stats["timings"]["dense"] > 0
    assert repo.progress == sorted(repo.progress) and repo.progress[-1] == 99


async def test_chunks_are_embedded_longest_first_and_keep_their_own_vectors(repo):
    await repo.ingest()
    lengths = [len(t) for t in repo.embedded]
    assert lengths == sorted(lengths, reverse=True)
    for path, symbol in (("a.py", "add"), ("b.py", "subtract"), ("c.py", "multiply")):
        hits = await codeindex.RepoIndex(str(repo.id)).search(symbol, "dense", k=1)
        assert hits[0]["path"] == path


async def test_an_unchanged_repo_embeds_nothing(repo):
    await repo.ingest()
    before = await repo.indexed()
    saved = await repo.ingest()
    assert repo.embedded == []
    assert (saved.stats["files_embedded"], saved.stats["files_reused"]) == (0, 3)
    assert await repo.indexed() == before and len(before) == 3


async def test_only_changed_files_are_embedded_and_removed_files_disappear(repo):
    await repo.ingest()
    repo.write("a.py", "add_numbers")
    (repo.source / "b.py").unlink()
    repo.write("d.py", "divide")
    saved = await repo.ingest()
    assert sorted(t.splitlines()[0] for t in repo.embedded) == ["# a.py :: add_numbers", "# d.py :: divide"]
    assert (saved.stats["files_embedded"], saved.stats["files_reused"]) == (2, 1)
    assert await repo.indexed() == {("a.py", "add_numbers"), ("c.py", "multiply"), ("d.py", "divide")}
    assert await repo.recorded() == {"a.py", "c.py", "d.py"}


async def test_a_crash_midway_never_leaves_a_file_marked_as_indexed(repo, monkeypatch):
    await repo.ingest()
    repo.write("a.py", "add_numbers")
    upsert = codeindex.RepoIndex.upsert

    async def crash(self, *args) -> None:
        await upsert(self, *args)  # the vectors arrive, then the worker dies
        raise RuntimeError("power cut")

    with monkeypatch.context() as m:
        m.setattr(codeindex.RepoIndex, "upsert", crash)
        with pytest.raises(RuntimeError, match="power cut"):
            await repo.ingest()
    assert (await repo.row()).status == "failed"
    assert await repo.recorded() == {"b.py", "c.py"}

    repo.write("a.py", "add")  # back to the first version, which was indexed before the crash
    await repo.ingest()
    assert len(repo.embedded) == 1
    assert await repo.indexed() == {("a.py", "add"), ("b.py", "subtract"), ("c.py", "multiply")}


async def test_a_new_index_version_invalidates_every_file(repo, monkeypatch):
    await repo.ingest()
    monkeypatch.setattr("app.repo_walk.INDEX_VERSION", INDEX_VERSION + 1)
    saved = await repo.ingest()
    assert (saved.stats["files_embedded"], saved.stats["files_reused"]) == (3, 0)
