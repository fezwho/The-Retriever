from app import vectorstore
from app.embeddings import embed
from app.lexical import index


from app.config import settings
from app.rerank import rerank


async def retrieve(question: str, mode: str = "hybrid+rerank", k: int = 10) -> list[dict]:
    base, _, stage = mode.partition("+")
    candidates = await retrieve_candidates(question, base, k=settings.rerank_pool)
    if stage == "rerank":
        return await rerank(question, candidates, top_n=k)
    return candidates[:k]


def rrf(rankings: list[list[dict]], k: int = 60) -> list[dict]:
    scores: dict[tuple, float] = {}
    merged: dict[tuple, dict] = {}
    for ranking in rankings:
        for rank, p in enumerate(ranking, start=1):
            key = (p["source"], p["chunk_index"])
            merged[key] = {**merged.get(key, {}), **p}   # keep both retrievers' scores
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
    ordered = sorted(scores, key=scores.__getitem__, reverse=True)
    return [{**merged[key], "rrf": round(scores[key], 4)} for key in ordered]


async def retrieve_candidates(question: str, mode: str = "hybrid", k: int = 10, pool: int = 30) -> list[dict]:
    dense: list[dict] = []
    lexical: list[dict] = []
    if mode in ("dense", "hybrid"):
        [vec] = await embed([question], "query")
        dense = [{**p, "dense_score": round(s, 3)} for s, p in vectorstore.search(vec, pool)]
    if mode in ("bm25", "hybrid"):
        lexical = [{**p, "bm25_score": round(s, 2)} for s, p in index.search(question, pool)]
    if mode == "dense":
        return dense[:k]
    if mode == "bm25":
        return lexical[:k]
    return rrf([dense, lexical])[:k]