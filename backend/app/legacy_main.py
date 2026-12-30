import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app import llm, rag, rerank, vectorstore
from app.embeddings import embed
from app.ingestion import ingest_pdf
from app.lexical import index
from app import agent


@asynccontextmanager
async def lifespan(app: FastAPI):
    vectorstore.ensure_collection()
    await asyncio.to_thread(index.rebuild)  # BM25 lives in memory, so rebuild it from Qdrant at startup
    await asyncio.to_thread(rerank.warmup)  # pay the model load now, not on the first user's request
    yield


app = FastAPI(title="Retriever API", lifespan=lifespan)

UPLOAD_DIR = Path("data/uploads")
MAX_UPLOAD_MB = 20


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    answer: str


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    try:
        answer = await llm.chat([{"role": "user", "content": request.message}])
    except llm.LLMError:
        raise HTTPException(status_code=502, detail="LLM backend unavailable")
    return ChatResponse(answer=answer)


def sse(event: str, data: dict) -> str:
    # SSE wire format: "event: name", "data: payload", then a blank line
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.post("/chat/stream")
async def chat_stream_endpoint(request: ChatRequest):
    async def event_generator():
        try:
            async for token in llm.chat_stream([{"role": "user", "content": request.message}]):
                yield sse("token", {"text": token})
            yield sse("done", {})
        except llm.LLMError:
            yield sse("error", {"detail": "LLM backend unavailable"})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/ask/stream")
async def ask_stream(request: ChatRequest):
    async def event_generator():
        try:
            sources = await rag.retrieve(request.message)
            yield sse("sources", {"sources": [
                {"id": i, "source": s["source"], "page": s["page"], "score": s["rerank_score"], "snippet": s["text"][:200]}
                for i, s in enumerate(sources, start=1)
            ]})
            if not sources:
                yield sse("token", {"text": rag.NOT_FOUND})
                yield sse("done", {})
                return
            async for token in llm.chat_stream(rag.build_messages(request.message, sources)):
                yield sse("token", {"text": token})
            yield sse("done", {})
        except llm.LLMError:
            yield sse("error", {"detail": "LLM backend unavailable"})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/documents")
async def upload_document(file: UploadFile = File(...)):
    name = Path(file.filename or "").name  # .name strips any path components a client might send
    if not name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    data = await file.read()
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File larger than {MAX_UPLOAD_MB} MB")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest = UPLOAD_DIR / name
    dest.write_bytes(data)

    # PDF parsing is CPU-bound and blocking, so run it in a worker thread
    chunks = await asyncio.to_thread(ingest_pdf, dest)
    if not chunks:
        raise HTTPException(status_code=422, detail="No extractable text (scanned PDF?)")
    try:
        vectors = await embed([c.text for c in chunks], "document")
    except llm.LLMError:
        raise HTTPException(status_code=502, detail="Embedding backend unavailable")
    await asyncio.to_thread(vectorstore.upsert_chunks, chunks, vectors)
    await asyncio.to_thread(index.rebuild)  # new chunks must be searchable by keyword too
    return {"filename": name, "chunks": len(chunks)}


@app.post("/agent/stream")
async def agent_stream(request: ChatRequest):
    async def event_generator():
        try:
            async for event, data in agent.run_agent(request.message):
                yield sse(event, data)
            yield sse("done", {})
        except llm.LLMError:
            yield sse("error", {"detail": "LLM backend unavailable"})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )