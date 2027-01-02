import asyncio

import httpx

from app.config import settings
from app.gateway import BASE_URLS


async def main() -> None:
    async with httpx.AsyncClient(timeout=20) as client:
        for name, base in BASE_URLS.items():
            key = getattr(settings, f"{name}_api_key")
            if not key:
                print(f"{name}: no key set")
                continue
            r = await client.get(f"{base}/models", headers={"Authorization": f"Bearer {key}"})
            if r.status_code != 200:
                print(f"{name}: HTTP {r.status_code}")
                continue
            ids = sorted(m["id"] for m in r.json()["data"])
            if name == "openrouter":
                ids = [i for i in ids if i.endswith(":free")]
            print(f"\n{name} ({len(ids)} models)\n" + "\n".join(ids))


asyncio.run(main())
