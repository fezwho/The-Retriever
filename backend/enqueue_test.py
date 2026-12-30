import asyncio
import sys

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Job


async def main(n: int) -> None:
    async with SessionLocal() as s:
        jobs = [Job(kind="noop", payload={"n": i}) for i in range(n)] + [Job(kind="boom")]
        s.add_all(jobs)
        await s.commit()
        ids = [j.id for j in jobs]
    while True:
        async with SessionLocal() as s:
            rows = (await s.execute(select(Job.status, Job.progress).where(Job.id.in_(ids)))).all()
        print([f"{st}:{pr}" for st, pr in rows])
        if all(st in ("done", "failed") for st, _ in rows):
            break
        await asyncio.sleep(1)


asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 4))
