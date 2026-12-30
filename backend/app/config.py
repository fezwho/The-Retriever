import os

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    ollama_base_url: str = "http://localhost:11434"
    chat_model: str = "qwen3.5:4b"
    chat_temperature: float = 0.0  # grounded QA wants low randomness; if you see repetition loops, try 0.1
    embed_model: str = "nomic-embed-text"
    code_embed_model: str = "jinaai/jina-embeddings-v2-base-code"

    embed_threads: int = os.cpu_count() or 1  # all logical cores; the ONNX default uses physical cores only

    model_cache_dir: str = "data/models"
    code_collection: str = "code_chunks"
    repos_dir: str = "data/repos"

    # Multi-provider LLM gateway (Groq -> Gemini / Google AI Studio -> OpenRouter)
    llm_provider_order: str = "groq,gemini,openrouter"
    groq_api_key: str | None = None
    groq_model: str = ""
    gemini_api_key: str | None = None
    gemini_model: str = ""
    openrouter_api_key: str | None = None
    openrouter_model: str = ""

    embed_dim: int = 768  # output size of nomic-embed-text
    qdrant_path: str = "data/qdrant"  # on-disk index folder, relative to where you run Python
    collection: str = "documents"
    top_k: int = 3
    rerank_gate: float = -6.5  # calibrated on ms-marco-MiniLM-L-6-v2 logits; recalibrate if the model or corpus changes

    # 127.0.0.1, not localhost: Windows tries IPv6 first, which costs 2 s per connection
    database_url: str = "postgresql+asyncpg://retriever:retriever_dev@127.0.0.1:5432/retriever"

    rerank_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"  # small and fast; compare against BAAI/bge-reranker-base
    rerank_pool: int = 20
    ask_passages: int = 6  # passages the model sees; chunks are at most 2000 characters
    qdrant_url: str | None = None  # set to use a Qdrant server; otherwise local on-disk mode

    job_lease_seconds: float = 120  # a silent worker loses its job after this; live ones renew 4 times per lease
    worker_heartbeat_file: str | None = None  # touched while the worker is alive; Compose uses it as a healthcheck

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
