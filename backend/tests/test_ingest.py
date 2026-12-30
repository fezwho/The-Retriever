import subprocess

from app import codeindex, ingest
from app.config import settings
from app.db import SessionLocal
from app.embedding import embed_dense
from app.ingest import ingest_repo
from app.models import Repo


async def test_ingest_records_commit_and_step_timings(db, tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    for n, name in enumerate(["add", "subtract", "multiply"]):  # a.py is shortest, c.py longest
        (source / f"{'abc'[n]}.py").write_text(f"def {name}(a, b):\n" + "    a = b\n" * 5 * n + "    return a\n")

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

    progress: list[int] = []
    lengths: list[int] = []

    async def report(pct: int) -> None:
        progress.append(pct)

    def spy(texts: list[str]) -> list[list[float]]:
        lengths.extend(map(len, texts))
        return embed_dense(texts)

    monkeypatch.setattr(ingest, "embed_dense", spy)

    try:
        await ingest_repo({"repo_id": str(repo.id), "url": source.as_uri()}, report)
        async with SessionLocal() as s:
            saved = await s.get(Repo, repo.id)
        assert saved.status == "ready"
        assert saved.stats["commit"] == git("rev-parse", "HEAD")
        assert set(saved.stats["timings"]) == {"clone", "chunk", "dense", "sparse", "upsert"}
        assert lengths == sorted(lengths, reverse=True)
        assert progress == sorted(progress) and progress[-1] == 99
        for path, symbol in (("a.py", "add"), ("b.py", "subtract"), ("c.py", "multiply")):
            hits = await codeindex.RepoIndex(str(repo.id)).search(symbol, "dense", k=1)
            assert hits[0]["path"] == path  # reordering kept every vector with its own chunk
        assert saved.stats["timings"]["clone"] > 0 and saved.stats["timings"]["dense"] > 0
    finally:
        await codeindex.RepoIndex(str(repo.id)).delete()
