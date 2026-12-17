import asyncio
import json
import re
import statistics
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

from app.lexical import index
from app.retrieval import retrieve

K_VALUES = (1, 3, 5, 10)
GOLDEN = Path("evals/golden.jsonl")
HISTORY = Path("evals/history.jsonl")
STRICT = "--strict" in sys.argv


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", s.lower()).strip()


def is_hit(p: dict, r: dict) -> bool:
    if p["source"] != r["source"]:
        return False
    if STRICT:  # the chunk must contain the evidence phrase, not merely come from the right page
        return norm(r["evidence"]) in norm(p["text"])
    return p["page"] in r["pages"]


async def main(label: str, mode: str) -> None:
    index.rebuild()
    rows = [json.loads(l) for l in GOLDEN.read_text(encoding="utf-8").splitlines() if l.strip()]
    ranks = defaultdict(list)
    per_q, relevant_scores = {}, []
    misses = []
    no_answer = defaultdict(list)

    for r in rows:
        results = await retrieve(r["question"], mode, max(K_VALUES))
        if not r["pages"]:
            score = results[0].get("rerank_score") if results else None
            if score is None and mode == "dense" and results:
                score = results[0]["dense_score"]
            if score is not None:
                no_answer[r["type"]].append(score)
            continue
        rank = next((i for i, p in enumerate(results, 1) if is_hit(p, r)), None)
        per_q[r["question"]] = rank
        if rank is not None and results:
            hit = results[rank - 1]
            s = hit.get("rerank_score")
            if s is None and mode == "dense":
                s = hit["dense_score"]
            if s is not None:
                relevant_scores.append(s)
        ranks[r["type"]].append(rank)
        ranks["ALL"].append(rank)
        if rank is None or rank > 5:
            misses.append((r["type"], rank, r["question"]))

    summary = {}
    for t, rs in ranks.items():
        n = len(rs)
        summary[t] = {
            "n": n,
            **{f"recall@{k}": round(sum(1 for x in rs if x and x <= k) / n, 2) for k in K_VALUES},
            "mrr": round(sum(1 / x for x in rs if x) / n, 2),
        }

    print(f"\n=== {label} ===")
    for t, s in summary.items():
        print(f"{t:11} n={s['n']:<3} " + "  ".join(f"{k}={v}" for k, v in s.items() if k != "n"))
    if relevant_scores:
        print(
            f"\nlowest score of a correct chunk: {min(relevant_scores):.3f}  "
            f"(median={statistics.median(relevant_scores):.3f}, max={max(relevant_scores):.3f})"
        )
    all_no_answer = [s for scores in no_answer.values() for s in scores]
    for t, scores in no_answer.items():
        print(f"highest {t} top score: {max(scores):.3f}  (all: {[round(x, 3) for x in scores]})")
    print("\nmisses (rank > 5):")
    for t, rank, q in misses:
        print(f"  [{t}] rank={rank}  {q}")

    Path("evals/runs").mkdir(parents=True, exist_ok=True)
    Path(f"evals/runs/{label}.json").write_text(json.dumps(per_q, indent=1), encoding="utf-8")

    with HISTORY.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"label": label, "summary": summary,
                            "max_off_topic": max(all_no_answer, default=None)}) + "\n")


if __name__ == "__main__":
    mode = next((a for a in sys.argv[2:] if not a.startswith("--")), "hybrid+rerank")
    asyncio.run(main(sys.argv[1], mode))