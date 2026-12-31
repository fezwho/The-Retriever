import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import codeindex, rerank
from app.api import files, graph, health, impact, jobs, repos
from app.embedding import dense_dim, query_sparse


@asynccontextmanager
async def lifespan(app: FastAPI):
    await codeindex.ensure_collection()
    # load every local model now, not on the first user's request
    await asyncio.to_thread(dense_dim)
    await asyncio.to_thread(query_sparse, "warm up")
    await asyncio.to_thread(rerank.warmup)
    yield


app = FastAPI(title="The Retriever v2", lifespan=lifespan)
app.include_router(health.router)
app.include_router(jobs.router)
app.include_router(repos.router)
app.include_router(files.router)
app.include_router(graph.router)
app.include_router(impact.router)
