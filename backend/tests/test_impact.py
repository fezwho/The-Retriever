import uuid

import pytest
from sqlalchemy import func, insert, select, update

from app import codeindex, impact
from app.db import SessionLocal
from app.models import ImpactReview, Repo, RepoFile

PATHS = ["httpx/_client.py", "httpx/__init__.py", "httpx/sub/__init__.py", "tests/test_client.py", "README.md"]


def hit(path: str, symbol: str = "", score: float = 0.5, start: int = 1) -> dict:
    return {"path": path, "symbol": symbol, "score": score, "start_line": start, "end_line": start + 5}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("crash in `_client.py`.", {"httpx/_client.py"}),
        ('File "/usr/lib/site-packages/httpx/_client.py", line 9', {"httpx/_client.py"}),
        ('File "C:\\env\\httpx\\_client.py", line 9', {"httpx/_client.py"}),
        ("see other/_client.py", set()),
        ("the client is broken", set()),
        ("see __init__.py", set()),  # which one?
        ("see httpx/sub/__init__.py", {"httpx/sub/__init__.py"}),
    ],
)
def test_files_named_in_the_text(text, expected):
    assert impact.named_paths(text, PATHS) == expected


def test_source_files_are_told_from_the_rest():
    others = ["tests/a.py", "docs/a.py", "pkg/test_a.py", "a.test.ts", "README.md", "pyproject.toml"]
    assert not any(map(impact.is_source, others))
    assert all(map(impact.is_source, ["httpx/_client.py", "src/latest.py", "web/app.tsx", "contest/a.py"]))


def test_group_keeps_rank_and_merges_symbols():
    hits = [hit("b.py", "B.run"), hit("a.py", "<top>"), hit("b.py", "B.run"), hit("b.py", "stop"), hit("a.py", "A")]
    files = impact.group(hits, named={"missed.py"})
    assert [f["path"] for f in files] == ["b.py", "a.py", "missed.py"]
    assert [[s["name"] for s in f["symbols"]] for f in files] == [["B.run", "stop"], ["A"], []]
    assert [f["named"] for f in files] == [False, False, True]


@pytest.fixture
async def url(client, monkeypatch):
    async def search(self, query, mode="hybrid", k=10):
        return [hit("README.md"), hit("httpx/_client.py", "Client.send")]

    monkeypatch.setattr(codeindex.RepoIndex, "search", search)
    repo_id = (await client.post("/repos", json={"url": "https://github.com/encode/httpx"})).json()["id"]
    async with SessionLocal() as s:
        await s.execute(insert(RepoFile), [{"repo_id": uuid.UUID(repo_id), "path": p, "hash": "x"} for p in PATHS])
        await s.execute(update(Repo).values(status="ready"))
        await s.commit()
    return f"/repos/{repo_id}/impact"


async def test_marks_come_back_with_the_same_text_and_can_be_changed(client, url):
    text = "Redirects drop the cookies"

    async def marks():
        body = (await client.post(url, json={"text": text + "\n"})).json()  # spacing does not matter
        assert [f["path"] for f in body["other"]] == ["README.md"]
        return {f["path"]: f["relevant"] for f in body["source"]}

    mark = {"text": text, "path": "httpx/_client.py"}
    assert await marks() == {"httpx/_client.py": None}
    for value in (True, False, None):
        assert (await client.put(f"{url}/marks", json={**mark, "relevant": value})).status_code == 204
        assert await marks() == {"httpx/_client.py": value}
    async with SessionLocal() as s:
        assert await s.scalar(select(func.count()).select_from(ImpactReview)) == 0


async def test_bad_input_is_rejected(client, url):
    assert (await client.post(url, json={"text": "short"})).status_code == 422
    assert (await client.post(url, json={"text": "x" * 10_001})).status_code == 422
    unknown = {"text": "long enough text", "path": "../secret", "relevant": True}
    assert (await client.put(f"{url}/marks", json=unknown)).status_code == 404
