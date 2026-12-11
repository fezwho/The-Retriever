import sys
from pathlib import Path

from app.ingestion import ingest_pdf

chunks = ingest_pdf(Path(sys.argv[1]))
lengths = [len(c.text) for c in chunks]
print(f"{len(chunks)} chunks | avg {sum(lengths) // len(lengths)} chars | min {min(lengths)} | max {max(lengths)}")
for c in chunks[:3]:
    print(f"\n--- {c.source} p.{c.page} chunk {c.chunk_index} ---\n{c.text}")