import uuid

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

import atexit
from app.config import settings
from app.ingestion import Chunk

client = QdrantClient(url=settings.qdrant_url) if settings.qdrant_url else QdrantClient(path=settings.qdrant_path)
atexit.register(client.close)

def ensure_collection() -> None:
    if not client.collection_exists(settings.collection):
        client.create_collection(
            settings.collection,
            vectors_config=VectorParams(size=settings.embed_dim, distance=Distance.COSINE),
        )


def upsert_chunks(chunks: list[Chunk], vectors: list[list[float]]) -> None:
    points = [
        PointStruct(
            # deterministic ID: re-indexing the same file overwrites instead of duplicating
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{c.source}:{c.chunk_index}")),
            vector=v,
            payload={"text": c.text, "source": c.source, "page": c.page, "chunk_index": c.chunk_index},
        )
        for c, v in zip(chunks, vectors)
    ]
    client.upsert(settings.collection, points=points)


def search(vector: list[float], k: int = 5) -> list[tuple[float, dict]]:
    result = client.query_points(settings.collection, query=vector, limit=k)
    return [(p.score, p.payload) for p in result.points]


def all_payloads() -> list[dict]:
    payloads, offset = [], None
    while True:
        # scroll pages through every stored point; we only need payloads, not vectors
        points, offset = client.scroll(
            settings.collection, limit=256, offset=offset, with_payload=True, with_vectors=False
        )
        payloads.extend(p.payload for p in points)
        if offset is None:
            return payloads