"""Answer quality on an indexed repo, through the real ask pipeline.

python run_answer_eval.py <repo_id> <eval.jsonl> <label> [--provider groq] [--pause 20]
python run_answer_eval.py --regrade <eval.jsonl> <label>      score the saved answers again, no model call

Each answerable question carries `evidence`, a quote that must be in the file at the indexed commit, and `must`,
patterns that a right answer has to match. Each unanswerable one carries `absent`, a pattern that must match no
indexed file. Both are checked before anything runs, so a label cannot quietly be wrong about the source.
Matching patterns finds missing facts, not extra false claims: read the saved answers before quoting a score.
One provider is pinned, because a failover halfway would mix two models. Runs resume where they stopped.
"""

import argparse
import asyncio
import json
import re
import sys
import time
import uuid
from pathlib import Path

from sqlalchemy import select

from app import ask, gateway
from app.config import settings
from app.db import SessionLocal
from app.models import Repo, RepoFile

ATTEMPTS = 6


def grade(row: dict, result: dict) -> str:
    refused = result["status"] == "refused"
    if "absent" in row:
        return "correct" if refused else "invented"
    if refused:
        return "refused"
    return "correct" if all(re.search(p, result["answer"], re.I) for p in row["must"]) else "wrong"


def summarize(rows: list[dict], results: dict[str, dict]) -> dict[str, int]:
    answerable = [r for r in rows if "absent" not in r]
    grades = {r["id"]: grade(r, results[r["id"]]) for r in rows}
    of = [grades[r["id"]] for r in answerable]
    return {
        "answerable": len(answerable),
        "correct": of.count("correct"),
        "wrong": of.count("wrong"),
        "refused": of.count("refused"),
        "evidence_in_passages": sum(results[r["id"]]["evidence_found"] for r in answerable),
        "unanswerable": len(rows) - len(answerable),
        "refused_correctly": sum(grades[r["id"]] == "correct" for r in rows if "absent" in r),
    }


def label_problems(rows: list[dict], sources: dict[str, str]) -> list[str]:
    problems = []
    for r in rows:
        if "absent" in r:
            found = [path for path, text in sources.items() if re.search(r["absent"], text, re.I)]
            if found:
                problems.append(f"{r['id']}: {r['absent']!r} does appear in {found[0]}")
        elif r["evidence"] not in sources.get(r["file"], ""):
            problems.append(f"{r['id']}: the evidence is not in {r['file']}")
    return problems


def load(out: Path) -> dict:
    return json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"results": {}}


def save(out: Path, data: dict) -> None:
    out.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


async def ask_once(repo: Repo, row: dict) -> dict | None:
    result = {"evidence_found": False, "passages": [], "problems": [], "draft": ""}
    async for event, data in ask.answer(str(repo.id), repo.url, repo.stats.get("commit"), row["question"]):
        if event == "error":
            return None
        if event == "token":
            result["draft"] += data["text"]
        if event == "sources":
            result["passages"] = [f"{p['path']}:{p['start_line']}-{p['end_line']}" for p in data["passages"]]
            result["evidence_found"] = any(row.get("evidence", "\0") in p["text"] for p in data["passages"])
        if event == "citations":
            result["cited"], result["problems"] = data["cited"], data["problems"]
        if event == "done":
            result |= {k: data[k] for k in ("status", "answer", "reason")} | {"total_ms": data["timings_ms"]["total"]}
    if result["status"] == "answered":  # a draft only matters when it was thrown away
        del result["draft"]
    return result


async def run(args: argparse.Namespace, rows: list[dict], out: Path) -> dict:
    async with SessionLocal() as s:
        repo = await s.get(Repo, uuid.UUID(args.target[0]))
        if repo is None or repo.status != "ready":
            sys.exit("the repo is not indexed")
        paths = (await s.scalars(select(RepoFile.path).where(RepoFile.repo_id == repo.id))).all()
    commit = repo.stats.get("commit")
    if {r["indexed_commit"] for r in rows} != {commit}:
        sys.exit(f"the eval was built for another commit than the indexed one ({commit})")
    root = Path(settings.repos_dir) / str(repo.id)
    sources = {p: (root / p).read_text(encoding="utf-8", errors="replace") for p in paths}
    if problems := label_problems(rows, sources):
        sys.exit("\n".join(problems))
    provider = next((p for p in gateway.PROVIDERS if p.name == args.provider), None)
    if provider is None:
        sys.exit(f"{args.provider} has no key and model set")
    gateway.PROVIDERS[:] = [provider]

    data = load(out)
    pinned = {"provider": provider.name, "model": provider.model, "commit": commit}
    if data["results"] and {k: data[k] for k in pinned} != pinned:
        sys.exit("this label holds a run with another model or commit, choose a new label")
    data |= pinned
    for row in rows:
        if row["id"] in data["results"]:
            continue
        for _ in range(ATTEMPTS):
            if result := await ask_once(repo, row):
                break
            await asyncio.sleep(max(5.0, provider.cooldown_until - time.monotonic() + 1))
        else:
            sys.exit("the provider stopped answering, run the same command later to resume")
        data["results"][row["id"]] = result
        save(out, data)
        print(f"{row['id']:22} {grade(row, result):9} {result['total_ms']} ms", flush=True)
        await asyncio.sleep(args.pause)
    return data


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("target", nargs="+")
    parser.add_argument("--provider", default="groq")
    parser.add_argument("--pause", type=float, default=20, help="seconds between questions, for free-tier token limits")
    parser.add_argument("--regrade", action="store_true")
    args = parser.parse_args()
    if len(args.target) != (2 if args.regrade else 3):
        parser.error("see the usage at the top of this file")
    eval_path, label = args.target[-2:]
    rows = [json.loads(line) for line in Path(eval_path).read_text(encoding="utf-8").splitlines()]
    out = Path("evals/runs") / f"ask-{label}.json"
    data = load(out) if args.regrade else asyncio.run(run(args, rows, out))
    data["summary"] = summarize(rows, data["results"])
    data["grades"] = {r["id"]: grade(r, data["results"][r["id"]]) for r in rows}
    save(out, data)
    print(json.dumps(data["summary"], indent=1))


if __name__ == "__main__":
    main()
