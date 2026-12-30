import asyncio

import pytest
from sqlalchemy import update

from app.db import SessionLocal
from app.models import Job

HTTPX = "https://github.com/encode/httpx"

BAD_URLS = [
    "http://github.com/a/b",
    "https://gitlab.com/a/b",
    "https://github.com/a/b; rm -rf /",
    "https://github.com/a/..",
    "git@github.com:a/b.git",
    "https://github.com/a",
]


@pytest.mark.parametrize("url", BAD_URLS)
async def test_rejects_unsafe_or_non_github_urls(client, url):
    r = await client.post("/repos", json={"url": url})
    assert r.status_code == 422


async def test_register_creates_repo_and_job_together(client):
    r = await client.post("/repos", json={"url": "https://github.com/encode/httpx.git"})
    assert r.status_code == 201
    repo = r.json()
    assert repo["url"] == "https://github.com/encode/httpx" and repo["status"] == "queued"
    job = (await client.get(f"/jobs/{repo['job_id']}")).json()
    assert job["kind"] == "ingest_repo" and job["payload"]["repo_id"] == repo["id"]


async def test_registering_again_joins_the_ingest_already_queued(client):
    first = (await client.post("/repos", json={"url": HTTPX})).json()
    r = await client.post("/repos", json={"url": HTTPX})
    assert r.status_code == 200
    assert (r.json()["id"], r.json()["job_id"]) == (first["id"], first["job_id"])


@pytest.mark.parametrize("finished", ["done", "failed"])
async def test_registering_after_the_ingest_ended_reindexes(client, finished):
    first = (await client.post("/repos", json={"url": HTTPX})).json()
    async with SessionLocal() as s:
        await s.execute(update(Job).values(status=finished))
        await s.commit()
    again = (await client.post("/repos", json={"url": HTTPX})).json()
    assert again["id"] == first["id"] and again["job_id"] != first["job_id"]
    assert again["status"] == "queued"


async def test_simultaneous_requests_queue_one_ingest(client):
    replies = await asyncio.gather(*(client.post("/repos", json={"url": HTTPX}) for _ in range(8)))
    assert sorted(r.status_code for r in replies) == [200] * 7 + [201]
    assert len({r.json()["job_id"] for r in replies}) == 1
    assert len((await client.get("/jobs")).json()) == 1


async def test_simultaneous_reindex_requests_queue_one_ingest(client):
    await client.post("/repos", json={"url": HTTPX})
    async with SessionLocal() as s:
        await s.execute(update(Job).values(status="done"))
        await s.commit()
    replies = await asyncio.gather(*(client.post("/repos", json={"url": HTTPX}) for _ in range(8)))
    assert {r.status_code for r in replies} == {200}
    assert len({r.json()["job_id"] for r in replies}) == 1
    assert len((await client.get("/jobs")).json()) == 2  # the finished one and a single new one


async def test_search_requires_an_indexed_repo(client):
    repo = (await client.post("/repos", json={"url": "https://github.com/encode/httpx"})).json()
    r = await client.post(f"/repos/{repo['id']}/search", json={"query": "x"})
    assert r.status_code == 409
