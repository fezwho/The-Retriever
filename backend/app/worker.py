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
# another worker has locked, so no job is ever claimed twice. Stale 'running' jobs
# (a crashed worker) are reclaimed after 10 minutes, up to MAX_ATTEMPTS.
CLAIM = text("""
    UPDATE jobs SET status = 'running', started_at = now(), attempts = attempts + 1
    WHERE id = (
        SELECT id FROM jobs
        WHERE attempts < :max
          AND (status = 'queued' OR (status = 'running' AND started_at < now() - interval '10 minutes'))
        ORDER BY created_at
        FOR UPDATE SKIP LOCKED
        LIMIT 1
    )
    RETURNING id, kind, payload, attempts
""")


async def noop(payload: dict, report) -> dict:
    for i in range(1, 6):
        await asyncio.sleep(1)
        await report(i * 20)
    return {"echo": payload}


HANDLERS = {"noop": noop, "ingest_repo": ingest_repo}


async def process(job) -> None:
    async def report(pct: int) -> None:
        async with SessionLocal() as s:
            await s.execute(text("UPDATE jobs SET progress = :p WHERE id = :id"), {"p": pct, "id": job.id})
            await s.commit()

    progress, error = 100, None
    try:
        payload = job.payload if isinstance(job.payload, dict) else json.loads(job.payload)
        await HANDLERS[job.kind](payload, report)
        status = "done"
    except Exception:
        status = "queued" if job.attempts < MAX_ATTEMPTS else "failed"  # retry until attempts run out
        progress, error = 0, traceback.format_exc()[-2000:]
    finished = status in ("done", "failed")
    async with SessionLocal() as s:
        await s.execute(
            text("""UPDATE jobs SET status = :st, error = :err, progress = :pr,
                    finished_at = CASE WHEN CAST(:fin AS boolean) THEN now() END WHERE id = :id"""),
            {"st": status, "err": error, "pr": progress, "fin": finished, "id": job.id},
        )
        await s.commit()


async def heartbeat(path: Path) -> None:
    """A separate task, so a long job still counts as alive but a blocked event loop does not."""
    while True:
        path.touch()
        await asyncio.sleep(HEARTBEAT_SECONDS)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    if settings.worker_heartbeat_file:
        # keep the reference: asyncio only holds tasks weakly
        beat = asyncio.create_task(heartbeat(Path(settings.worker_heartbeat_file)))
        beat.add_done_callback(lambda t: log.error("heartbeat stopped: %s", t.exception()) if not t.cancelled() else None)
    log.info("worker started")
    while True:
        async with SessionLocal() as s:
            row = (await s.execute(CLAIM, {"max": MAX_ATTEMPTS})).first()
            await s.commit()
        if row is None:
            await asyncio.sleep(POLL_SECONDS)
            continue
        log.info("claimed %s (%s, attempt %d)", row.id, row.kind, row.attempts)
        await process(row)


if __name__ == "__main__":
    asyncio.run(main())