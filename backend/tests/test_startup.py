from app import main


async def test_every_local_model_is_loaded_before_the_first_question(monkeypatch):
    loaded = []
    monkeypatch.setattr(main, "dense_dim", lambda: loaded.append("embedding"))
    monkeypatch.setattr(main, "query_sparse", lambda _: loaded.append("keywords"))
    monkeypatch.setattr(main.rerank, "warmup", lambda: loaded.append("reranker"))
    async with main.lifespan(main.app):
        assert sorted(loaded) == ["embedding", "keywords", "reranker"]
