import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import codeindex
from app.api import files, graph, health, impact, jobs, repos
from app.embedding import dense_dim


@asynccontextmanager
async def lifespan(app: FastAPI):
    await codeindex.ensure_collection()
    await asyncio.to_thread(dense_dim)  # load the embedding model now, not on the first user's request
    yield


app = FastAPI(title="The Retriever v2", lifespan=lifespan)
app.include_router(health.router)
app.include_router(jobs.router)
app.include_router(repos.router)
app.include_router(files.router)
app.include_router(graph.router)
app.include_router(impact.router)
