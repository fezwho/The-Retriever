import asyncio
import sys

from app import vectorstore
from app.embeddings import embed


async def main(question: str) -> None:
    [vector] = await embed([question], "query")
    for score, p in vectorstore.search(vector, k=5):
        print(f"\n{score:.3f} | {p['source']} p.{p['page']}\n{p['text'][:300]}...")


asyncio.run(main(" ".join(sys.argv[1:])))