import asyncio
import json
import logging
import traceback
from pathlib import Path

from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal
from app.ingest import ingest_repo

log = logging.getLogger("worker")
MAX_ATTEMPTS = 3
POLL_SECONDS = 2
HEARTBEAT_SECONDS = 15

# Atomically claim one job. FOR UPDATE SKIP LOCKED makes concurrent workers skip rows
# another worker has locked, so no job is ever claimed twice. A claim is a lease: the worker
# renews it while it works, so only the job of a dead worker is claimed again, up to MAX_ATTEMPTS.
CLAIM = text("""
    UPDATE jobs SET status = 'running', started_at = now(), attempts = attempts + 1,
                    lease_until = now() + make_interval(secs => CAST(:lease AS double precision))
    WHERE id = (
        SELECT id FROM jobs
        WHERE attempts < :max
          AND (status = 'queued' OR (status = 'running' AND lease_until < now()))
        ORDER BY created_at
        FOR UPDATE SKIP LOCKED
        LIMIT 1
    )
    RETURNING id, kind, payload, attempts
""")

# A worker that dies on the last attempt leaves a job nobody may claim. Close it, and its repo with it.
FAIL_DEAD = text("""
    WITH dead AS (
        UPDATE jobs SET status = 'failed', progress = 0, lease_until = NULL, finished_at = now(), error = :err
        WHERE status = 'running' AND attempts >= :max AND lease_until < now()
        RETURNING id
    )
    UPDATE repos SET status = 'failed', error = :err WHERE job_id IN (SELECT id FROM dead)
""")

# Every later write names the attempt it belongs to. A new claim raises `attempts`, so a worker
# that lost its job matches no row and cannot overwrite the new owner's progress or result.
OWNED = "WHERE id = :id AND status = 'running' AND attempts = :attempt"
# S608: these are built from the constant above, and every value is a bound parameter
RENEW = text(f"UPDATE jobs SET lease_until = now() + make_interval(secs => CAST(:lease AS double precision)) {OWNED}")  # noqa: S608
REPORT = text(f"UPDATE jobs SET progress = :p {OWNED}")  # noqa: S608
FINISH = text(f"""UPDATE jobs SET status = :st, error = :err, progress = :pr, lease_until = NULL,
                  finished_at = CASE WHEN CAST(:fin AS boolean) THEN now() END {OWNED}""")  # noqa: S608


async def claim():
    async with SessionLocal() as s:
        await s.execute(FAIL_DEAD, {"max": MAX_ATTEMPTS, "err": "the worker stopped responding"})
        row = (await s.execute(CLAIM, {"max": MAX_ATTEMPTS, "lease": settings.job_lease_seconds})).first()
        await s.commit()
    return row


async def write_owned(job, statement, **values) -> bool:
    """Runs an update on a job we hold. False means another worker owns it now."""
    async with SessionLocal() as s:
        result = await s.execute(statement, {"id": job.id, "attempt": job.attempts, **values})
        await s.commit()
    return result.rowcount == 1


async def keep_lease(job) -> None:
    """Renews until the lease is lost, then returns. A database hiccup is retried, not fatal."""
    while True:
        await asyncio.sleep(settings.job_lease_seconds / 4)
        try:
            if not await write_owned(job, RENEW, lease=settings.job_lease_seconds):
                return
        except Exception as exc:
            log.warning("could not renew the lease of %s: %s", job.id, exc)


async def noop(payload: dict, report) -> dict:
    for i in range(1, 6):
        await asyncio.sleep(1)
        await report(i * 20)
    return {"echo": payload}


HANDLERS = {"noop": noop, "ingest_repo": ingest_repo}


async def process(job) -> None:
    async def report(pct: int) -> None:
        await write_owned(job, REPORT, p=pct)

    async def run() -> None:
        payload = job.payload if isinstance(job.payload, dict) else json.loads(job.payload)
        await HANDLERS[job.kind](payload, report)

    work, lease = asyncio.create_task(run()), asyncio.create_task(keep_lease(job))
    try:
        await asyncio.wait({work, lease}, return_when=asyncio.FIRST_COMPLETED)
        if not work.done():
            log.warning("lost the lease of %s (attempt %d), stopping", job.id, job.attempts)
            return  # the new owner decides the outcome
        progress, error = 100, None
        try:
            work.result()
            status = "done"
        except Exception:
            status = "queued" if job.attempts < MAX_ATTEMPTS else "failed"  # retry until attempts run out
            progress, error = 0, traceback.format_exc()[-2000:]
        finished = status in ("done", "failed")
        if not await write_owned(job, FINISH, st=status, err=error, pr=progress, fin=finished):
            log.warning("result of %s (attempt %d) dropped, another worker owns it", job.id, job.attempts)
    finally:
        work.cancel()
        lease.cancel()
        await asyncio.gather(work, lease, return_exceptions=True)  # let cancelled work clean up first


async def heartbeat(path: Path) -> None:
    """A separate task, so a long job still counts as alive but a blocked event loop does not."""
    while True:
        path.touch()  # noqa: ASYNC240 - one tiny write; it should block when the loop is stuck
        await asyncio.sleep(HEARTBEAT_SECONDS)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    if settings.worker_heartbeat_file:
        # keep the reference: asyncio only holds tasks weakly
        beat = asyncio.create_task(heartbeat(Path(settings.worker_heartbeat_file)))
        beat.add_done_callback(lambda t: t.cancelled() or log.error("heartbeat stopped: %s", t.exception()))
    log.info("worker started")
    while True:
        row = await claim()
        if row is None:
            await asyncio.sleep(POLL_SECONDS)
            continue
        log.info("claimed %s (%s, attempt %d)", row.id, row.kind, row.attempts)
        await process(row)


if __name__ == "__main__":
    asyncio.run(main())
