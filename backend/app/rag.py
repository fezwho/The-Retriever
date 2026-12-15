import asyncio

from app import vectorstore
from app.config import settings
from app.embeddings import embed

from app import llm

from app import retrieval
from app.config import settings

PROMPT_VERSION = "v2"
SYSTEM_PROMPT = (
    "You answer questions using ONLY the numbered context passages provided. "
    "Answer in one to three sentences and put a citation like [1] right after each claim. "
    "Quote only text that appears verbatim in a passage. "
    "If the passages do not contain the answer, reply with exactly: "
    "\"I don't know based on the provided documents.\" and nothing else. "
    "Never give an answer and a refusal in the same reply. Do not use outside knowledge."
)

NOT_FOUND = "I couldn't find anything relevant in the uploaded documents."


async def retrieve(question: str) -> list[dict]:
    hits = await retrieval.retrieve(question, "hybrid+rerank", k=settings.top_k)
    # per-chunk gate: weak passages in positions 2 to 5 are noise a 2B model tends to latch onto
    return [h for h in hits if h["rerank_score"] >= settings.rerank_gate]


def build_messages(question: str, sources: list[dict]) -> list[dict]:
    context = "\n\n".join(
        f"[{i}] ({s['source']}, p.{s['page']})\n{s['text']}" for i, s in enumerate(sources, start=1)
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
    ]

async def answer(question: str) -> tuple[str, list[dict]]:
    sources = await retrieve(question)
    if not sources:
        return NOT_FOUND, sources
    return await llm.chat(build_messages(question, sources)), sources