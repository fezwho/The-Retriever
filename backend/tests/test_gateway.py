import json
from types import SimpleNamespace

import httpx
import pytest

from app import gateway

KEY = "not-a-real-key"


def reply(*tokens: str) -> httpx.Response:
    lines = [f"data: {json.dumps({'choices': [{'delta': {'content': t}}]})}\n\n" for t in tokens]
    return httpx.Response(200, text="".join(lines) + "data: [DONE]\n\n")


class Providers:
    """Three providers whose HTTP replies are scripted, and a clock that only moves when told to."""

    def __init__(self, monkeypatch):
        self.replies, self.asked, self.now, self.timeouts = {}, [], 1000.0, {}
        monkeypatch.setattr(gateway, "time", SimpleNamespace(monotonic=lambda: self.now))
        providers = [gateway.Provider(n, f"https://{n}.test", KEY, f"{n}-model") for n in ("first", "second", "third")]
        monkeypatch.setattr(gateway, "PROVIDERS", providers)

        def client(**kwargs):
            return httpx.AsyncClient(transport=httpx.MockTransport(self.handle), **kwargs)

        monkeypatch.setattr(
            gateway, "httpx", SimpleNamespace(AsyncClient=client, HTTPError=httpx.HTTPError, Timeout=httpx.Timeout)
        )

    def handle(self, request: httpx.Request) -> httpx.Response:
        name = request.url.host.split(".")[0]
        self.asked.append(name)
        self.timeouts[name] = request.extensions["timeout"]["read"]
        result = self.replies[name]
        if isinstance(result, Exception):
            raise result
        return result() if callable(result) else result


@pytest.fixture
def providers(monkeypatch):
    return Providers(monkeypatch)


async def ask():
    return await gateway.complete([{"role": "user", "content": "hi"}])


async def test_the_first_provider_answers_and_no_other_is_asked(providers):
    providers.replies = {"first": reply("Hel", "lo")}
    assert await ask() == ("Hello", "first")
    assert providers.asked == ["first"]


@pytest.mark.parametrize(
    "failure",
    [
        httpx.Response(429, text="rate limit"),
        httpx.Response(500, text="broken"),
        httpx.ConnectError("offline"),
        httpx.ReadTimeout("no answer"),
        reply(),  # a 200 without any text
    ],
)
async def test_the_next_provider_takes_over(providers, failure):
    providers.replies = {"first": failure, "second": httpx.Response(429, text="also busy"), "third": reply("ok")}
    assert await ask() == ("ok", "third")
    assert providers.asked == ["first", "second", "third"]


async def test_a_failed_provider_is_skipped_until_its_cooldown_ends(providers):
    providers.replies = {"first": httpx.Response(429, headers={"retry-after": "90"}), "second": reply("b")}
    await ask()
    providers.replies = {"first": reply("a"), "second": lambda: reply("b")}
    providers.now += 89
    assert await ask() == ("b", "second")
    providers.now += 2
    assert await ask() == ("a", "first")


async def test_all_providers_failing_is_an_error(providers):
    providers.replies = dict.fromkeys(("first", "second", "third"), httpx.ConnectError("offline"))
    with pytest.raises(gateway.GatewayError, match="no provider available"):
        await ask()


async def test_a_break_after_the_first_token_is_not_answered_by_another_model(providers):
    async def broken():
        yield b'data: {"choices": [{"delta": {"content": "Half an"}}]}\n\n'
        raise httpx.ReadError("cut")

    providers.replies = {"first": httpx.Response(200, content=broken()), "second": reply("whole")}
    with pytest.raises(gateway.GatewayError, match="mid-stream"):
        await ask()
    assert providers.asked == ["first"]


async def test_a_provider_that_only_sends_keepalives_is_given_up(providers):
    async def queued():
        for _ in range(100):
            providers.now += 1
            yield b": PROCESSING\n\n"
        yield b'data: {"choices": [{"delta": {"content": "late"}}]}\n\n'

    providers.replies = {"first": httpx.Response(200, content=queued()), "second": reply("quick")}
    started = providers.now
    assert await ask() == ("quick", "second")
    assert providers.now - started < 20


async def test_only_the_last_available_provider_may_take_long(providers):
    providers.replies = {"first": httpx.Response(500), "second": httpx.Response(500), "third": reply("ok")}
    await ask()
    assert providers.timeouts["first"] == providers.timeouts["second"] < 20 <= providers.timeouts["third"]


async def test_the_key_is_never_logged(providers, caplog):
    providers.replies = {"first": httpx.Response(401, text="bad key"), "second": reply("ok")}
    with caplog.at_level("DEBUG"):
        await ask()
    assert "cooling down" in caplog.text and KEY not in caplog.text
