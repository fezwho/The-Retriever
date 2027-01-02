"""Does search bring up the passage that holds the answer? Uses the search and reranker of the ask endpoint.

python run_find_eval.py <repo_id> <eval.jsonl> <label> [source folder, if the clone is only inside Docker]

Each question lists quotes, any of which answers it. A question counts when a passage shown to the model holds one.
Tune on the -dev set only. The other sets are for confirming a change once, otherwise they stop being a fair check.
"""

import asyncio
import json
import sys
import time
import uuid
from collections import defaultdict
from pathlib import Path

from app.ask import find_passages
from app.config import settings
from app.db import SessionLocal
from app.models import Repo


def holds(passages: list[dict], evidence: list[list[str]]) -> bool:
    return any(p["path"] == path and quote in p["text"] for p in passages for path, quote in evidence)


def label_problems(rows: list[dict], root: Path) -> list[str]:
    return [
        f"{r['id']}: the quote is not in {path}"
        for r in rows
        for path, quote in r["evidence"]
        if quote not in (root / path).read_text(encoding="utf-8", errors="replace")
    ]


async def main(repo_id: str, eval_path: str, label: str, source_dir: str = "") -> None:
    rows = [json.loads(line) for line in Path(eval_path).read_text(encoding="utf-8").splitlines()]  # noqa: ASYNC240
    async with SessionLocal() as s:
        repo = await s.get(Repo, uuid.UUID(repo_id))
    if repo is None or repo.status != "ready":
        sys.exit("the repo is not indexed")
    if {r["indexed_commit"] for r in rows} != {repo.stats.get("commit")}:
        sys.exit("the eval was built for another commit than the indexed one")
    if problems := label_problems(rows, Path(source_dir or f"{settings.repos_dir}/{repo_id}")):
        sys.exit("\n".join(problems))
    await find_passages(repo_id, "load the models")
    found, started = {}, time.perf_counter()
    for r in rows:
        found[r["id"]] = holds(await find_passages(repo_id, r["question"]), r["evidence"])
    seconds = round((time.perf_counter() - started) / len(rows), 2)
    kinds = defaultdict(list)
    for r in rows:
        kinds[r["kind"]].append(found[r["id"]])
    out = {
        "eval": Path(eval_path).name,
        "found": sum(found.values()),
        "questions": len(rows),
        "by_kind": {k: f"{sum(v)}/{len(v)}" for k, v in kinds.items()},
        "seconds_per_question": seconds,
        "missed": [i for i, ok in found.items() if not ok],
    }
    path = Path("evals/runs") / f"find-{label}.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")  # noqa: ASYNC240
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:]))
