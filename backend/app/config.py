from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    ollama_base_url: str = "http://localhost:11434"
    chat_model: str = "qwen3.5:4b"
    chat_temperature: float = 0.0  # grounded QA wants low randomness; if you see repetition loops, try 0.1
    embed_model: str = "nomic-embed-text"

    model_config = {"env_file": ".env"}
    
    embed_dim: int = 768              # output size of nomic-embed-text
    qdrant_path: str = "data/qdrant"  # on-disk index folder, relative to where you run Python
    collection: str = "documents"
    top_k: int = 3
    rerank_gate: float = -6.5  # calibrated on ms-marco-MiniLM-L-6-v2 logits; recalibrate if the model or corpus changes

    rerank_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"  # small and fast; compare against BAAI/bge-reranker-base
    rerank_pool: int = 20
    qdrant_url: str | None = None  # set to use a Qdrant server; otherwise local on-disk mode


settings = Settings()
