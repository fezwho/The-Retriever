from pathlib import Path

from app import codeindex
from app.chunking import CodeChunk
from app.embedding import chunk_text, embed_dense, embed_sparse


async def seed(repo_id: str, path: str, symbol: str, text: str) -> None:
    chunks = [CodeChunk(path, "python", "function_definition", symbol, 1, 3, text)]
    texts = [chunk_text(c) for c in chunks]
    await codeindex.RepoIndex(repo_id).upsert(chunks, embed_dense(texts), embed_sparse(texts))


async def test_search_never_crosses_repo_boundaries():
    await codeindex.ensure_collection()
    a, b = "test-repo-a", "test-repo-b"
    try:
        for r in (a, b):
            await codeindex.RepoIndex(r).delete()
        await seed(a, "a.py", "parse_invoice", "def parse_invoice(raw): return raw.split(',')")
        await seed(b, "b.py", "parse_invoice_secret", "def parse_invoice_secret(raw): return PRIVATE_TOKEN")
        for mode in ("dense", "bm25", "hybrid"):
            hits = await codeindex.RepoIndex(a).search("parse invoice", mode, k=10)
            assert hits, mode
            assert {h["repo_id"] for h in hits} == {a}
            assert all("PRIVATE_TOKEN" not in h["text"] for h in hits)
    finally:
        for r in (a, b):
            await codeindex.RepoIndex(r).delete()


def test_only_the_tenant_scoped_wrapper_queries_qdrant():
    allowed = {"codeindex.py", "vectorstore.py"}  # vectorstore.py is v1 code, deleted when we migrate
    offenders = [
        p.name
        for p in Path("app").rglob("*.py")
        if p.name not in allowed and "query_points(" in p.read_text(encoding="utf-8")
    ]
    assert offenders == []
