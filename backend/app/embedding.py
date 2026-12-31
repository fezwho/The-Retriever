import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from fastembed import SparseTextEmbedding, TextEmbedding

from app.chunking import CodeChunk
from app.config import settings

# Memory grows with the square of the token count, and embedded data can be 5,000 tokens in 2,000 characters. Eight
# texts run at once, so without a limit one such line gets the worker killed. Ordinary code stays below 900 tokens.
MAX_TOKENS = 1024

_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_CAMEL = re.compile(r"([a-z0-9])([A-Z])")


@lru_cache
def _dense_model() -> TextEmbedding:
    embedding = TextEmbedding(
        model_name=settings.code_embed_model,
        cache_dir=settings.model_cache_dir,
        threads=1,  # one core per text, and embed_dense runs many texts at once
    )
    embedding.model.tokenizer.enable_truncation(MAX_TOKENS)  # fastembed has no option for this
    return embedding


@lru_cache
def _sparse_model() -> SparseTextEmbedding:
    return SparseTextEmbedding(
        model_name="Qdrant/bm25",
        cache_dir=settings.model_cache_dir,
    )


def dense_dim() -> int:
    return len(next(iter(_dense_model().embed(["dimension probe"]))))


def expand_identifiers(text: str) -> str:
    """Append the sub-words of snake_case and CamelCase identifiers, so 'async client' finds AsyncClient."""
    extra: list[str] = []
    for ident in sorted(set(_ID.findall(text))):
        parts = _CAMEL.sub(r"\1 \2", ident).replace("_", " ").split()
        if len(parts) > 1:
            extra.extend(p.lower() for p in parts)
    return text + "\n" + " ".join(extra)


def chunk_text(c: CodeChunk) -> str:
    return f"# {c.path} :: {c.symbol}\n{c.text}"  # the header gives each chunk its location and symbol


def embed_dense(texts: list[str]) -> list[list[float]]:
    """One text per run. A batch is padded to its longest text, and spreading one run over all cores scales worse
    than giving each core its own text. The vectors are the same (see DECISIONS.md)."""
    model = _dense_model()  # loaded here, so that the threads share it

    def embed(text: str) -> list[float]:
        return next(iter(model.embed([text], batch_size=1))).tolist()

    with ThreadPoolExecutor(settings.embed_threads) as pool:
        return list(pool.map(embed, texts))


def embed_sparse(texts: list[str]) -> list[tuple[list[int], list[float]]]:
    expanded = [expand_identifiers(t) for t in texts]
    return [(s.indices.tolist(), s.values.tolist()) for s in _sparse_model().embed(expanded, batch_size=16)]


def query_dense(q: str) -> list[float]:
    return next(iter(_dense_model().query_embed(q))).tolist()


def query_sparse(q: str) -> tuple[list[int], list[float]]:
    s = next(iter(_sparse_model().query_embed(expand_identifiers(q))))
    return s.indices.tolist(), s.values.tolist()
