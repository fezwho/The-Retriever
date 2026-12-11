import asyncio
import sys
from pathlib import Path

from app import vectorstore
from app.embeddings import embed
from app.ingestion import ingest_pdf


async def main(pdf: str) -> None:
    chunks = ingest_pdf(Path(pdf))
    vectors = await embed([c.text for c in chunks], "document")
    vectorstore.ensure_collection()
    vectorstore.upsert_chunks(chunks, vectors)
    print(f"indexed {len(chunks)} chunks, vector dim {len(vectors[0])}")


asyncio.run(main(sys.argv[1]))