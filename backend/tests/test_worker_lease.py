import asyncio

import pytest

from app import worker
from app.config import settings
from app.db import SessionLocal
from app.models import Job, Repo

LEASE = 0.8


@pytest.fixture
def handler(db, monkeypatch):
    """Registers a job handler for the test and shortens the lease."""
    monkeypatch.setattr(settings, "job_lease_seconds", LEASE)
    return lambda fn: monkeypatch.setitem(worker.HANDLERS, "probe", fn)


async def enqueue() -> Job:
    async with SessionLocal() as s:
        job = Job(kind="probe")
        s.add(job)
        await s.commit()
    return job


async def load(job: Job) -> Job:
    async with SessionLocal() as s:
        return await s.get(Job, job.id)


async def test_a_job_longer_than_its_lease_is_not_claimed_twice(handler):
    async def slow(payload, report):
        await asyncio.sleep(LEASE * 3)

    handler(slow)
    job = await enqueue()
    first = asyncio.create_task(worker.process(await worker.claim()))
    while not first.done():
        assert await worker.claim() is None  # the second worker, polling the whole time
        await asyncio.sleep(0.05)
    await first
    done = await load(job)
    assert (done.status, done.attempts, done.lease_until) == ("done", 1, None)


async def test_the_job_of_a_dead_worker_is_claimed_after_its_lease(handler):
    job = await enqueue()
    assert (await worker.claim()).id == job.id  # this worker dies: it never renews
    assert await worker.claim() is None
    await asyncio.sleep(LEASE + 0.2)
    again = await worker.claim()
    assert (again.id, again.attempts) == (job.id, 2)


async def test_a_worker_that_lost_its_lease_stops_and_changes_nothing(handler):
    cancelled = asyncio.Event()

    async def stuck(payload, report):
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            await report(77)  # a late write from the old owner
            cancelled.set()
            raise

    handler(stuck)
    job = await enqueue()
    old = await worker.claim()
    await asyncio.sleep(LEASE + 0.2)
    new = await worker.claim()
    await asyncio.wait_for(worker.process(old), timeout=5)
    assert cancelled.is_set()
    now = await load(job)
    assert (now.status, now.attempts, now.progress) == ("running", new.attempts, 0)


async def test_a_late_result_does_not_overwrite_the_new_owner(handler):
    async def quick(payload, report):
        return None

    handler(quick)
    job = await enqueue()
    old = await worker.claim()
    await asyncio.sleep(LEASE + 0.2)
    await worker.claim()
    await worker.process(old)  # finishes before it notices the lease is gone
    assert (await load(job)).status == "running"


async def test_a_failing_job_is_retried_then_fails(handler):
    async def broken(payload, report):
        raise RuntimeError("no luck")

    handler(broken)
    job = await enqueue()
    for _ in range(worker.MAX_ATTEMPTS):
        await worker.process(await worker.claim())
    assert await worker.claim() is None
    failed = await load(job)
    assert (failed.status, failed.attempts) == ("failed", 3) and "no luck" in failed.error


async def test_a_worker_dying_on_the_last_attempt_fails_the_job_and_its_repo(handler):
    job = await enqueue()
    async with SessionLocal() as s:
        repo = Repo(url="https://github.com/test/dead", owner="test", name="dead", status="indexing", job_id=job.id)
        s.add(repo)
        await s.commit()
    for _ in range(worker.MAX_ATTEMPTS):
        assert (await worker.claim()).id == job.id
        await asyncio.sleep(LEASE + 0.2)
    assert await worker.claim() is None
    async with SessionLocal() as s:
        repo = await s.get(Repo, repo.id)
    assert ((await load(job)).status, repo.status, repo.error) == ("failed", "failed", "the worker stopped responding")
