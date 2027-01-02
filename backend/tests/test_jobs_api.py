async def test_ready_checks_database(client):
    r = await client.get("/health/ready")
    assert r.status_code == 200 and r.json()["database"] == "ok"


async def test_create_then_get_job(client):
    r = await client.post("/jobs", json={"kind": "noop", "payload": {"x": 1}})
    assert r.status_code == 201
    job = r.json()
    assert job["status"] == "queued" and job["attempts"] == 0
    r = await client.get(f"/jobs/{job['id']}")
    assert r.status_code == 200 and r.json()["payload"] == {"x": 1}


async def test_unknown_kind_is_rejected(client):
    r = await client.post("/jobs", json={"kind": "rm -rf", "payload": {}})
    assert r.status_code == 422


async def test_missing_job_is_404(client):
    r = await client.get("/jobs/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404


async def test_list_is_newest_first(client):
    for i in range(3):
        await client.post("/jobs", json={"kind": "noop", "payload": {"i": i}})
    jobs = (await client.get("/jobs?limit=2")).json()
    assert [j["payload"]["i"] for j in jobs] == [2, 1]
