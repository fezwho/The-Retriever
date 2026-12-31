import json
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx

from app.config import settings

log = logging.getLogger("gateway")

BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openrouter": "https://openrouter.ai/api/v1",
}
CONNECT_SECONDS, READ_SECONDS = 5.0, 60.0
FIRST_TOKEN_SECONDS = 10.0  # then the next provider gets its turn. Normal is 1 to 2 seconds.


class GatewayError(Exception):
    """No provider could answer, or a stream broke after it had started."""


@dataclass
class Provider:
    name: str
    base_url: str
    api_key: str
    model: str
    fails: int = 0
    cooldown_until: float = 0.0

    def available(self) -> bool:
        return time.monotonic() >= self.cooldown_until

    def penalize(self, status: int | None = None, retry_after: str | None = None) -> None:
        self.fails += 1
        if status in (401, 403, 404):  # bad key or retired model: retrying won't help
            seconds = 900.0
        else:  # exponential backoff: 30s, 60s, 120s, capped at one hour
            seconds = min(30.0 * 2 ** (self.fails - 1), 3600.0)
        try:
            if retry_after:
                seconds = max(seconds, float(retry_after))
        except ValueError:
            pass
        self.cooldown_until = time.monotonic() + seconds
        log.warning("%s cooling down %.0fs (status=%s, fails=%d)", self.name, seconds, status, self.fails)

    def succeed(self) -> None:
        self.fails = 0


def build_providers() -> list[Provider]:
    providers = []
    for name in (n.strip() for n in settings.llm_provider_order.split(",")):
        key = getattr(settings, f"{name}_api_key", None)
        model = getattr(settings, f"{name}_model", "")
        if name in BASE_URLS and key and model:
            providers.append(Provider(name, BASE_URLS[name], key, model))
    return providers


PROVIDERS = build_providers()


async def stream_chat(messages: list[dict], temperature: float = 0.0) -> AsyncIterator[tuple[str, str]]:
    """Yields ("provider", name) once, then ("token", text) pieces."""
    candidates = [p for p in PROVIDERS if p.available()]
    for p in candidates:
        # The last one may be slow: a late answer is better than none.
        patience = READ_SECONDS if p is candidates[-1] else FIRST_TOKEN_SECONDS
        deadline = time.monotonic() + patience
        timeout = httpx.Timeout(patience, connect=CONNECT_SECONDS)
        payload = {"model": p.model, "messages": messages, "stream": True, "temperature": temperature}
        headers = {"Authorization": f"Bearer {p.api_key}"}
        started = False
        try:
            async with httpx.AsyncClient(base_url=p.base_url, timeout=timeout) as client:
                async with client.stream("POST", "/chat/completions", json=payload, headers=headers) as r:
                    if r.status_code != 200:
                        body = (await r.aread()).decode(errors="replace")[:300]
                        log.warning("%s HTTP %s: %s", p.name, r.status_code, body)
                        p.penalize(r.status_code, r.headers.get("retry-after"))
                        continue
                    async for line in r.aiter_lines():
                        if not started and time.monotonic() > deadline:
                            break  # queued providers send keepalives, which the read timeout does not catch
                        if not line.startswith("data: "):
                            continue
                        data = line[6:]
                        if data == "[DONE]":
                            break
                        choices = json.loads(data).get("choices") or []
                        delta = choices[0].get("delta", {}).get("content") if choices else None
                        if delta:
                            if not started:
                                started = True
                                p.succeed()
                                yield "provider", p.name
                            yield "token", delta
            if started:
                return
            p.penalize()  # a 200 without text, or with none in time, counts as a failure
        except httpx.HTTPError as exc:
            if started:
                raise GatewayError(f"{p.name} failed mid-stream: {exc}") from exc
            p.penalize()
    raise GatewayError("no provider available")


async def complete(messages: list[dict], temperature: float = 0.0) -> tuple[str, str]:
    provider, parts = "", []
    async for kind, value in stream_chat(messages, temperature):
        if kind == "provider":
            provider = value
        else:
            parts.append(value)
    return "".join(parts), provider
