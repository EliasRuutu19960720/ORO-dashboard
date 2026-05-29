import asyncio
import json
import re

import httpx


async def main():
    headers = {"User-Agent": "SN15-ORO-Dashboard/1.0", "Accept": "application/json"}
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as c:
        for url in [
            "https://api.taostats.io/api/dtao/pool/latest/v1?netuid=15",
            "https://api.taostats.io/api/subnet/registration_cost/latest/v1?netuid=15",
            "https://api.taostats.io/api/subnet/registration_cost/latest/v1",
        ]:
            try:
                r = await c.get(url, headers=headers)
                print(url, r.status_code, r.text[:500])
            except Exception as e:
                print(url, "ERR", e)

        r = await c.get(
            "https://taostats.io/subnets/15/registration",
            headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"},
        )
        print("html", r.status_code, len(r.text))
        m = re.search(
            r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', r.text, re.S
        )
        blob = r.text
        for term in [
            "0.0317",
            "registration_cost",
            "self.__next_f",
            "pool/latest",
            "Latest Registration",
        ]:
            print(term, blob.count(term))
        # RSC flight chunks often contain JSON numbers
        nums = re.findall(r"registration_cost[^,]{0,80}", blob)
        print("registration_cost snippets", nums[:5])
        prices = re.findall(r'"price":"?([0-9.eE+-]+)"?', blob)
        print("prices sample", prices[:10])
        # subtitle pattern from page title
        m = re.search(r"([0-9]+\.[0-9]+)\s*·\s*SN15", blob)
        print("subtitle match", m.group(1) if m else None)


if __name__ == "__main__":
    asyncio.run(main())
