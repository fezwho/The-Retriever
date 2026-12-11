import asyncio
import sys
from pathlib import Path

from app import vectorstore
from app.embeddings import embed
from app.ingestion import ingest_pdf


async def main(folder: str) -> None:
    vectorstore.ensure_collection()
    for pdf in sorted(Path(folder).glob("*.pdf")):
        chunks = ingest_pdf(pdf)
        if not chunks:
            print(f"skipped (no text layer): {pdf.name}")
            continue
        vectors = await embed([c.text for c in chunks], "document")
        vectorstore.upsert_chunks(chunks, vectors)
        print(f"{pdf.name}: {len(chunks)} chunks")


asyncio.run(main(sys.argv[1]))