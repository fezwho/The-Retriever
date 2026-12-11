from app.ingestion import split_text
from app.lexical import tokenize
from app.retrieval import rrf


def test_chunks_stay_within_size_plus_overlap():
    for chunk in split_text("word " * 1000, 200, 30):
        assert len(chunk) <= 200 + 30 + 1


def test_tokenizer_folds_curly_apostrophes():
    assert tokenize("one’s own") == tokenize("one's own")


def test_rrf_prefers_chunk_ranked_by_both_lists():
    a, b, c = (
        {"source": "s", "chunk_index": 1},
        {"source": "s", "chunk_index": 2},
        {"source": "s", "chunk_index": 3},
    )
    assert rrf([[a, b], [c, a]])[0]["chunk_index"] == 1