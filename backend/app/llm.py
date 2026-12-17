import json

import httpx

from app.config import settings


class LLMError(Exception):
    """Raised when the LLM backend is unreachable or returns an error."""


async def chat(messages: list[dict]) -> str:
    payload = {
        "model": settings.chat_model,
        "messages": messages,
        "stream": False,
        "think": False,
        "options": {"temperature": settings.chat_temperature, "seed": 0},
    }
    async with httpx.AsyncClient(base_url=settings.ollama_base_url, timeout=120) as client:
        try:
            response = await client.post("/api/chat", json=payload)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise LLMError(str(exc)) from exc
    return response.json()["message"]["content"]

from collections.abc import AsyncIterator


async def chat_stream(messages: list[dict]) -> AsyncIterator[str]:
    payload = {
        "model": settings.chat_model,
        "messages": messages,
        "stream": True,
        "think": False,
        "options": {"temperature": settings.chat_temperature, "seed": 0},
    }
    try:
        async with httpx.AsyncClient(base_url=settings.ollama_base_url, timeout=120) as client:
            async with client.stream("POST", "/api/chat", json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    if chunk.get("done"):
                        break
                    yield chunk["message"]["content"]
    except httpx.HTTPError as exc:
        raise LLMError(str(exc)) from exc
    

async def chat_with_tools(messages: list[dict], tools: list[dict] | None) -> dict:
    payload = {
        "model": settings.chat_model,
        "messages": messages,
        "stream": False,   # tool calls arrive as one complete message
        "think": False,
        "options": {"temperature": settings.chat_temperature, "seed": 0},
    }
    if tools:
        payload["tools"] = tools
    async with httpx.AsyncClient(base_url=settings.ollama_base_url, timeout=300) as client:
        try:
            response = await client.post("/api/chat", json=payload)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise LLMError(str(exc)) from exc
    return response.json()["message"]