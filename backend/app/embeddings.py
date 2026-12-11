import httpx

from app.config import settings
from app.llm import LLMError

# nomic-embed-text is trained with task prefixes: skipping them hurts retrieval quality
PREFIX = {"document": "search_document: ", "query": "search_query: "}


async def embed(texts: list[str], kind: str, batch_size: int = 16) -> list[list[float]]:
    prefix = PREFIX[kind]
    vectors: list[list[float]] = []
    try:
        async with httpx.AsyncClient(base_url=settings.ollama_base_url, timeout=120) as client:
            for i in range(0, len(texts), batch_size):
                batch = [prefix + t for t in texts[i : i + batch_size]]
                response = await client.post(
                    "/api/embed", json={"model": settings.embed_model, "input": batch}
                )
                response.raise_for_status()
                vectors.extend(response.json()["embeddings"])
    except httpx.HTTPError as exc:
        raise LLMError(str(exc)) from exc
    return vectors