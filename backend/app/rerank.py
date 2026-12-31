import asyncio

from fastembed.rerank.cross_encoder import TextCrossEncoder

from app.config import settings

_model: TextCrossEncoder | None = None


def _get_model() -> TextCrossEncoder:
    global _model
    if _model is None:  # lazy load: the first call downloads the weights, so keep it off startup
        _model = TextCrossEncoder(model_name=settings.rerank_model, cache_dir=settings.model_cache_dir)
    return _model


def _rerank_sync(query: str, candidates: list[dict]) -> list[dict]:
    # one pair per run: a batch is padded to its longest text, which took 2.5 times as long for the same scores
    scores = list(_get_model().rerank(query, [c["text"] for c in candidates], batch_size=1))
    ranked = sorted(zip(scores, candidates, strict=True), key=lambda x: x[0], reverse=True)
    return [{**c, "rerank_score": round(float(s), 3)} for s, c in ranked]


async def rerank(query: str, candidates: list[dict], top_n: int = 5) -> list[dict]:
    if not candidates:
        return []
    ranked = await asyncio.to_thread(_rerank_sync, query, candidates)  # CPU-bound, keep the loop free
    return ranked[:top_n]


def warmup() -> None:
    _get_model()
