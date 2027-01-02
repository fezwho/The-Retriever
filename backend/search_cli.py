import asyncio
import sys

from app import codeindex


async def main(repo_id: str, query: str) -> None:
    for mode in ("dense", "bm25", "hybrid"):
        print(f"\n== {mode}")
        for h in await codeindex.RepoIndex(repo_id).search(query, mode, k=5):
            print(f"  {h['score']:<8} {h['path']}:{h['start_line']}-{h['end_line']}  {h['symbol']}")


asyncio.run(main(sys.argv[1], " ".join(sys.argv[2:])))
