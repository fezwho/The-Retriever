"""Builds a retrieval eval from git history: a commit subject is the query, the files it changed are the answer.

python build_code_eval.py <repo_dir> <out.jsonl> [commit]

Labels are free but noisy: a subject can be vague, and a commit can touch files a reader would not look for.
Pass the commit that was indexed (stats.commit), so that every labelled file exists in the index.
"""

import json
import random
import re
import subprocess
import sys
from pathlib import Path

from app.chunking import EXT

SEED, SAMPLE, MAX_COMMITS = 7, 120, 4000
MIN_SUBJECT, MAX_ANSWERS, MAX_CHANGED = 25, 6, 15
NOISE = re.compile(r"\b(bump|release|merge|revert|changelog|version \d)", re.IGNORECASE)
NOT_SOURCE = re.compile(r"(^|/)(tests?|docs?|examples?|scripts)/|(^|/)(test_[^/]*|conftest|[^/]*[._](test|spec))\.\w+$")
# snake_case, CamelCase, dotted.name, `code` or call()
IDENTIFIER = re.compile(r"`[^`]+`|\w+_\w+|\b[A-Za-z]*[a-z][A-Z]\w*|\b[A-Za-z_]\w*\.[A-Za-z_]\w+|\w+\(\)")


def is_source(path: str) -> bool:
    return Path(path).suffix in EXT and not NOT_SOURCE.search(path)


def clean(subject: str) -> str:
    return re.sub(r"\s*\(#\d+\)\s*$", "", subject).strip()  # the PR number is not part of the question


def pick(subject: str, changed: list[str], existing: set[str]) -> dict | None:
    """Turns one commit into an eval row, or None when it makes a poor question."""
    query = clean(subject)
    if len(query) < MIN_SUBJECT or NOISE.search(query) or len(changed) > MAX_CHANGED:
        return None
    source = [p for p in changed if is_source(p)]
    files = sorted(p for p in source if p in existing)
    if not 1 <= len(source) <= MAX_ANSWERS or len(files) != len(source):  # a file that is gone cannot be found
        return None
    return {"query": query, "files": files, "has_identifier": bool(IDENTIFIER.search(query))}


def git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, encoding="utf-8").stdout  # noqa: S603, S607


def main(repo: str, out: str, commit: str = "HEAD") -> None:
    commit = git(repo, "rev-parse", commit).strip()
    existing = set(git(repo, "ls-tree", "-r", "--name-only", commit).splitlines())
    # \x01 starts a commit and \x02 ends its subject: neither can appear in a path
    log = git(
        repo,
        "log",
        commit,
        "--no-merges",
        "--no-renames",
        "-n",
        str(MAX_COMMITS),
        "--name-only",
        "--format=%x01%H%x02%s%x02",
    )
    rows, seen = [], set()
    for entry in log.split("\x01")[1:]:
        sha, subject, names = entry.split("\x02")
        row = pick(subject, [n for n in names.split("\n") if n], existing)
        if row and row["query"].lower() not in seen:
            seen.add(row["query"].lower())
            rows.append({"sha": sha, "indexed_commit": commit, **row})
    sample = random.Random(SEED).sample(rows, min(SAMPLE, len(rows)))  # noqa: S311
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in sample)
    named = sum(r["has_identifier"] for r in sample)
    print(f"{len(rows)} usable commits, wrote {len(sample)} to {out} ({named} with an identifier) at {commit[:12]}")


if __name__ == "__main__":
    main(*sys.argv[1:])
