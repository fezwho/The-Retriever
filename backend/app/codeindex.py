import asyncio
import uuid

from qdrant_client import AsyncQdrantClient, models

from app.chunking import CodeChunk
from app.config import settings
from app.embedding import dense_dim, query_dense, query_sparse

_client: AsyncQdrantClient | None = None


def client() -> AsyncQdrantClient:
    global _client
    if _client is None:
        _client = AsyncQdrantClient(url=settings.qdrant_url)
    return _client


async def ensure_collection() -> None:
    c, name = client(), settings.code_collection
    if await c.collection_exists(name):
        return
    size = await asyncio.to_thread(dense_dim)
    await c.create_collection(
        name,
        vectors_config={"dense": models.VectorParams(size=size, distance=models.Distance.COSINE)},
        sparse_vectors_config={"bm25": models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )
    await c.create_payload_index(name, "repo_id", models.PayloadSchemaType.KEYWORD)


class RepoIndex:
    """The only door into the vector store. It cannot be built without a repo_id, and every read
    and write carries that filter, so an unfiltered query cannot be written by accident."""

    def __init__(self, repo_id: str):
        if not repo_id:
            raise ValueError("repo_id is required")
        self.repo_id = repo_id
        self._filter = models.Filter(
            must=[models.FieldCondition(key="repo_id", match=models.MatchValue(value=repo_id))]
        )

    async def delete(self) -> None:
        await client().delete(settings.code_collection, points_selector=models.FilterSelector(filter=self._filter))

    async def delete_except(self, keep: list[str]) -> None:
        """Drops every file not listed. Naming what stays also clears leftovers of an interrupted ingest."""
        outdated = models.Filter(
            must=self._filter.must,
            must_not=[models.FieldCondition(key="path", match=models.MatchAny(any=keep))] if keep else None,
        )
        await client().delete(settings.code_collection, points_selector=models.FilterSelector(filter=outdated))

    async def upsert(self, chunks: list[CodeChunk], dense, sparse) -> None:
        points = [
            models.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{self.repo_id}:{c.path}:{c.start_line}:{c.kind}:{c.symbol}")),
                vector={"dense": d, "bm25": models.SparseVector(indices=s[0], values=s[1])},
                payload={
                    "repo_id": self.repo_id,
                    "path": c.path,
                    "language": c.language,
                    "kind": c.kind,
                    "symbol": c.symbol,
                    "start_line": c.start_line,
                    "end_line": c.end_line,
                    "text": c.text,
                },
            )
            for c, d, s in zip(chunks, dense, sparse, strict=True)
        ]
        await client().upsert(settings.code_collection, points=points, wait=True)

    async def search(self, query: str, mode: str = "hybrid", k: int = 10) -> list[dict]:
        c, name, pool = client(), settings.code_collection, 30
        idx, val = await asyncio.to_thread(query_sparse, query)
        sparse_vec = models.SparseVector(indices=idx, values=val)
        if mode == "bm25":
            res = await c.query_points(
                name, query=sparse_vec, using="bm25", query_filter=self._filter, limit=k, with_payload=True
            )
        else:
            dense_vec = await asyncio.to_thread(query_dense, query)
            if mode == "dense":
                res = await c.query_points(
                    name, query=dense_vec, using="dense", query_filter=self._filter, limit=k, with_payload=True
                )
            else:
                res = await c.query_points(
                    name,
                    prefetch=[
                        models.Prefetch(query=dense_vec, using="dense", limit=pool, filter=self._filter),
                        models.Prefetch(query=sparse_vec, using="bm25", limit=pool, filter=self._filter),
                    ],
                    query=models.FusionQuery(fusion=models.Fusion.RRF),
                    limit=k,
                    with_payload=True,
                )
        return [{**p.payload, "score": round(p.score, 4)} for p in res.points]
