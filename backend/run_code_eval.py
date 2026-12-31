"""File-level retrieval eval on an indexed repo.

python run_code_eval.py <repo_id> <eval.jsonl> <label>

A query's rank is the position of the first labelled file among the distinct files returned.
"popular" is a baseline that ignores the query and always returns the files that are most often the answer.
It has seen the labels, so it is as strong as such a guess can be. Search has to beat it to mean anything.
"impact" is the ranking of the impact view: hybrid without tests, docs and config. The labels hold only source files,
so part of its lead over hybrid comes from how the eval was built. Compare it with "popular", not with hybrid.
"""

import asyncio
import json
import math
import sys
import uuid
from collections import Counter
from pathlib import Path

from app import codeindex
from app.db import SessionLocal
from app.impact import is_source
from app.models import Repo

MODES, KS, DEPTH = ("dense", "bm25", "hybrid"), (1, 3, 5, 10), 10
CHUNKS = 60  # several chunks share a file, so fetch enough to fill 10 distinct files


def file_rank(hits: list[dict], answers: set[str]) -> int | None:
    files = list(dict.fromkeys(h["path"] for h in hits))[:DEPTH]
    return next((i for i, path in enumerate(files, 1) if path in answers), None)


def popular(rows: list[dict]) -> list[dict]:
    counts = Counter(path for r in rows for path in r["files"])
    return [{"path": path} for path, _ in counts.most_common(DEPTH)]


def summarize(ranks: list[int | None]) -> dict[str, float]:
    n = len(ranks)
    result = {f"hit@{k}": sum(r is not None and r <= k for r in ranks) / n for k in KS}
    return result | {f"mrr@{DEPTH}": sum(1 / r for r in ranks if r) / n}


async def main(repo_id: str, eval_path: str, label: str) -> None:
    rows = [json.loads(line) for line in Path(eval_path).read_text(encoding="utf-8").splitlines()]  # noqa: ASYNC240
    async with SessionLocal() as s:
        repo = await s.get(Repo, uuid.UUID(repo_id))
    if repo is None or repo.status != "ready":
        sys.exit("the repo is not indexed")
    commit = repo.stats.get("commit")
    if {r["indexed_commit"] for r in rows} != {commit}:
        sys.exit(f"the eval was built for another commit than the indexed one ({commit})")

    index, ranks = codeindex.RepoIndex(repo_id), {m: [] for m in (*MODES, "impact")}
    ranks["popular"] = [file_rank(popular(rows), set(r["files"])) for r in rows]
    for row in rows:
        for mode in MODES:
            hits, answers = await index.search(row["query"], mode, k=CHUNKS), set(row["files"])
            ranks[mode].append(file_rank(hits, answers))
            if mode == "hybrid":
                ranks["impact"].append(file_rank([h for h in hits if is_source(h["path"])], answers))

    groups = {
        "all": list(range(len(rows))),
        "identifier": [i for i, r in enumerate(rows) if r["has_identifier"]],
        "plain text": [i for i, r in enumerate(rows) if not r["has_identifier"]],
    }
    summary = {}
    for name, idx in groups.items():
        if not idx:
            continue
        print(f"\n{name} (n={len(idx)}, one standard error is at most {50 / math.sqrt(len(idx)):.1f} points)")
        for mode in ranks:
            scores = summary[f"{name}/{mode}"] = summarize([ranks[mode][i] for i in idx])
            print(f"  {mode:<7}" + "  ".join(f"{k} {v:.3f}" for k, v in scores.items()))
    out = Path("evals/runs") / f"code-{label}.json"
    per_query = [{"query": r["query"], **{m: ranks[m][i] for m in ranks}} for i, r in enumerate(rows)]
    meta = {"label": label, "repo": repo.url, "commit": commit, "eval": Path(eval_path).name, "n": len(rows)}
    out.write_text(json.dumps({**meta, "summary": summary, "ranks": per_query}, indent=1) + "\n", encoding="utf-8")
    print(f"\nsaved {out}")


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:]))
