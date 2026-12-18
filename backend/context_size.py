import asyncio
import json
import statistics as st
from pathlib import Path

from app import rag
from app.config import settings
from app.lexical import index


async def main() -> None:
    index.rebuild()
    rows = [json.loads(l) for l in Path("evals/golden.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    questions = [r["question"] for r in rows if r["pages"]]
    for k in (3, 5):
        settings.top_k = k
        counts, chars = [], []
        for q in questions:
            sources = await rag.retrieve(q)
            counts.append(len(sources))
            chars.append(sum(len(s["text"]) for s in sources))
        capped = sum(c == k for c in counts)
        print(f"k={k}: mean {st.mean(counts):.2f} chunks, ~{st.mean(chars) / 4:.0f} context tokens, cap reached on {capped}/{len(questions)} questions")


asyncio.run(main())