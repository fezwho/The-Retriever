"""A small search eval that runs in CI: a frozen made-up repo, the real chunker, models and Qdrant, no hosted model."""

import json
from pathlib import Path

import pytest_asyncio

from app import codeindex
from app.ask import find_passages
from app.config import settings
from app.embedding import chunk_text, embed_dense, embed_sparse
from app.repo_walk import chunk_repo

FIXTURE = Path("tests/fixtures/parcels")
REPO = "test-repo-parcels"
QUESTIONS = [json.loads(line) for line in Path("tests/fixtures/parcels.jsonl").read_text(encoding="utf-8").splitlines()]


@pytest_asyncio.fixture
async def indexed():
    chunks, _, _ = chunk_repo(FIXTURE)
    texts = [chunk_text(c) for c in chunks]
    await codeindex.ensure_collection()
    index = codeindex.RepoIndex(REPO)
    await index.delete()
    await index.upsert(chunks, embed_dense(texts), embed_sparse(texts))
    yield
    await index.delete()


async def test_the_answer_is_among_the_first_passages(indexed, monkeypatch):
    monkeypatch.setattr(settings, "ask_passages", 3)  # the repo is tiny, so 6 would show a quarter of it
    missed = []
    for q in QUESTIONS:
        passages = await find_passages(REPO, q["question"])
        if not any(p["path"] == q["path"] and q["quote"] in p["text"] for p in passages):
            missed.append(q["question"])
    assert len(missed) <= 1, missed  # room for one, so that a harmless change of ranking does not block a commit
