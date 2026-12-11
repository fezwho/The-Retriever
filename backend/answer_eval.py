import asyncio
import json
import re
from pathlib import Path

from app import rag
from app.lexical import index

REFUSALS = ("don't know", "couldn't find")


async def main() -> None:
    index.rebuild()
    rows = [json.loads(l) for l in Path("evals/golden.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    stats = {"correct": [], "refused_ok": [], "cite_ok": []}
    for r in rows:
        refuse_expected = r["type"] == "unanswerable" or not r["pages"]
        if not refuse_expected and "answer_contains" not in r:
            continue
        text, sources = await rag.answer(r["question"])
        refused = any(p in text.lower() for p in REFUSALS)
        if refuse_expected:
            stats["refused_ok"].append(refused)
        else:
            stats["correct"].append(r["answer_contains"].lower() in text.lower())
            cited = [int(n) for n in re.findall(r"\[(\d+)\]", text)]
            stats["cite_ok"].append(bool(cited) and all(1 <= n <= len(sources) for n in cited))
        print(f"[{r['type']}] refused={refused} | {r['question'][:70]}")
    for name, vals in stats.items():
        print(f"{name}: {sum(vals)}/{len(vals)}")


asyncio.run(main())