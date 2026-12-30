import subprocess

from app import codeindex
from app.config import settings
from app.db import SessionLocal
from app.ingest import ingest_repo
from app.models import Repo


async def test_ingest_records_commit_and_step_timings(db, tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    (source / "a.py").write_text("def add(a, b):\n    return a + b\n")

    def git(*args: str) -> str:
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        return subprocess.run(
            ["git", "-C", str(source), *identity, *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    git("init")
    git("add", ".")
    git("commit", "-m", "first")
    monkeypatch.setattr(settings, "repos_dir", str(tmp_path / "clones"))
    async with SessionLocal() as s:
        repo = Repo(url="https://github.com/test/local", owner="test", name="local")
        s.add(repo)
        await s.commit()

    async def report(pct: int) -> None:
        pass

    try:
        await ingest_repo({"repo_id": str(repo.id), "url": source.as_uri()}, report)
        async with SessionLocal() as s:
            saved = await s.get(Repo, repo.id)
        assert saved.status == "ready"
        assert saved.stats["commit"] == git("rev-parse", "HEAD")
        assert set(saved.stats["timings"]) == {"clone", "chunk", "dense", "sparse", "upsert"}
        assert saved.stats["timings"]["clone"] > 0 and saved.stats["timings"]["dense"] > 0
    finally:
        await codeindex.RepoIndex(str(repo.id)).delete()
