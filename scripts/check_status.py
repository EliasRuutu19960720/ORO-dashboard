import asyncio
import json

import httpx


async def main():
    async with httpx.AsyncClient(
        timeout=30,
        base_url="https://api.oroagents.com",
        headers={"Accept": "application/json", "User-Agent": "SN15-ORO-Dashboard/1.0"},
    ) as c:
        r = await c.get(
            "/v1/public/agent-versions/06a0747c-a978-72bf-8000-883713771006/status"
        )
        print(json.dumps(r.json(), indent=2))


asyncio.run(main())
