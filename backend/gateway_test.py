import asyncio
import logging
import time

from app import gateway

logging.basicConfig(level=logging.INFO)


async def main() -> None:
    print("providers in order:", [(p.name, p.model) for p in gateway.PROVIDERS])
    t0 = time.perf_counter()
    text, provider = await gateway.complete(
        [{"role": "user", "content": "In one sentence, what is hybrid search?"}]
    )
    print(f"{provider} answered in {time.perf_counter() - t0:.1f}s: {text}")


asyncio.run(main())