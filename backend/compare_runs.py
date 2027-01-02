"""Lists the queries where two code eval runs differ: python compare_runs.py <label_a> <label_b> [mode]"""

import json
import sys
from pathlib import Path


def differences(a: dict, b: dict, mode: str) -> list[tuple[str, int | None, int | None]]:
    """(query, rank in a, rank in b), biggest gains of b first. Refuses runs that are not comparable."""
    if (a["eval"], a["commit"]) != (b["eval"], b["commit"]):
        raise ValueError("these runs used different questions or a different commit")
    ranks_b = {r["query"]: r[mode] for r in b["ranks"]}
    rows = [(r["query"], r[mode], ranks_b[r["query"]]) for r in a["ranks"] if r[mode] != ranks_b[r["query"]]]
    return sorted(rows, key=lambda x: (1 / x[1] if x[1] else 0) - (1 / x[2] if x[2] else 0))


if __name__ == "__main__":
    a, b = (json.loads(Path(f"evals/runs/code-{label}.json").read_text(encoding="utf-8")) for label in sys.argv[1:3])
    mode = sys.argv[3] if len(sys.argv) > 3 else "hybrid"
    rows = differences(a, b, mode)
    print(f"{mode}: {len(rows)} of {a['n']} queries differ ({sys.argv[1]} -> {sys.argv[2]})")
    for query, before, after in rows:
        print(f"  {before or 'miss':>4} -> {after or 'miss':<4}  {query}")
