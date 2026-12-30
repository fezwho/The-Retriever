import pytest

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


async def test_registering_twice_reindexes_the_same_repo(client):
    first = (await client.post("/repos", json={"url": "https://github.com/encode/httpx"})).json()
    r = await client.post("/repos", json={"url": "https://github.com/encode/httpx"})
    assert r.status_code == 200
    assert r.json()["id"] == first["id"] and r.json()["job_id"] != first["job_id"]


async def test_search_requires_an_indexed_repo(client):
    repo = (await client.post("/repos", json={"url": "https://github.com/encode/httpx"})).json()
    r = await client.post(f"/repos/{repo['id']}/search", json={"query": "x"})
    assert r.status_code == 409
