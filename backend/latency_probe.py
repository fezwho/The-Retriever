import asyncio
import sys
import time

import httpx

from app import rag
from app.config import settings
from app.lexical import index


async def ollama(client: httpx.AsyncClient, messages: list[dict], **options) -> dict:
    payload = {
        "model": settings.chat_model, "messages": messages, "stream": False, "think": False,
        "options": {"temperature": 0, "seed": 0, **options},
    }
    response = await client.post("/api/chat", json=payload)
    response.raise_for_status()
    return response.json()


async def main(question: str) -> None:
    index.rebuild()
    t0 = time.perf_counter()
    sources = await rag.retrieve(question)
    print(f"retrieval {time.perf_counter() - t0:.2f}s, {len(sources)} sources passed the gate")
    for i, s in enumerate(sources, 1):
        print(f"  [{i}] p.{s['page']} chunk {s['chunk_index']} score {s['rerank_score']}: {s['text'][:80]!r}")

    async with httpx.AsyncClient(base_url=settings.ollama_base_url, timeout=300) as client:
        # warm-up: loads the model and replaces any cached prompt, so the real call measures true prefill
        await ollama(client, [{"role": "user", "content": "hi"}], num_predict=1)
        # generating one token isolates prefill from generation
        data = await ollama(client, rag.build_messages(question, sources), num_predict=1)
    tokens, secs = data["prompt_eval_count"], data["prompt_eval_duration"] / 1e9
    print(f"{settings.chat_model}: prefill {tokens} tokens in {secs:.1f}s = {tokens / secs:.0f} tok/s")


asyncio.run(main(" ".join(sys.argv[1:])))