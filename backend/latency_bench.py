import asyncio
import json
import random
import statistics as st
from pathlib import Path

import httpx

from app import rag
from app.config import settings
from app.lexical import index

MODELS = ("qwen3.5:2b", "qwen3.5:4b")
KS = (3, 5)
N_QUESTIONS, REPEATS = 6, 2


def fresh(messages: list[dict]) -> list[dict]:
    # a unique prefix defeats Ollama's prompt cache, so every call measures true prefill
    return [{**messages[0], "content": f"[{random.random():.8f}] " + messages[0]["content"]}, *messages[1:]]


async def main() -> None:
    index.rebuild()
    rows = [json.loads(l) for l in Path("evals/golden.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    questions = [r["question"] for r in rows if r["pages"]][:N_QUESTIONS]

    prompts: dict[str, dict[int, list[dict]]] = {}
    for q in questions:
        prompts[q] = {}
        for k in KS:
            settings.top_k = k
            prompts[q][k] = rag.build_messages(q, await rag.retrieve(q))

    runs: dict[tuple, list[dict]] = {}
    async with httpx.AsyncClient(base_url=settings.ollama_base_url, timeout=600) as client:
        for _ in range(REPEATS):              # interleaved, so machine drift hits every cell equally
            for q in questions:
                for k in KS:
                    for model in MODELS:
                        r = await client.post("/api/chat", json={
                            "model": model, "messages": fresh(prompts[q][k]), "stream": False,
                            "think": False, "options": {"temperature": 0, "seed": 0},
                        })
                        r.raise_for_status()
                        runs.setdefault((model, k), []).append(r.json())

    for (model, k), data in sorted(runs.items()):
        prefill = st.median(d["prompt_eval_count"] / (d["prompt_eval_duration"] / 1e9) for d in data)
        decode = st.median(d["eval_count"] / (d["eval_duration"] / 1e9) for d in data)
        total = st.median((d["prompt_eval_duration"] + d["eval_duration"]) / 1e9 for d in data)
        print(
            f"{model} k={k}: prompt {st.median(d['prompt_eval_count'] for d in data):.0f} tok | "
            f"prefill {prefill:.0f} tok/s | answer {st.median(d['eval_count'] for d in data):.0f} tok | "
            f"decode {decode:.1f} tok/s | median prefill+decode {total:.1f}s"
        )


asyncio.run(main())