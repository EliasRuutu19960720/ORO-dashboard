import asyncio
import json
import re

import httpx

RAO = 1_000_000_000
NETUID = 15


def rao_to_tao(rao: str | int) -> float:
    return int(rao) / RAO


async def main():
    r = await httpx.AsyncClient(timeout=60).get(
        "https://taostats.io/subnets/15/registration",
        headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"},
    )
    blob = r.text

    # Alpha price from page chrome (e.g. "0.0317 · SN15 · ORO")
    alpha_m = re.search(r"([0-9]+\.[0-9]+)\s*·\s*SN15", blob)
    print("alpha from title", alpha_m.group(1) if alpha_m else None)

    # Find registration_cost pairs with netuid 15
    for pat in [
        r'\\"netuid\\":15[^}]{0,400}?registration_cost\\":\\"(\d+)\\"',
        r'registration_cost\\":\\"(\d+)\\"[^}]{0,200}?\\"netuid\\":15',
        r'"netuid":15[^}]{0,400}?"registration_cost":"(\d+)"',
    ]:
        hits = re.findall(pat, blob)
        print(pat[:50], "hits", len(hits), hits[:3])

    # Latest chart label area
    idx = blob.find("Latest Registration Cost")
    if idx >= 0:
        chunk = blob[idx : idx + 2500]
        costs = re.findall(r'registration_cost\\":\\"(\d+)\\"', chunk)
        print("near latest label costs", costs[:5])
        # also plain numbers after Bittensor svg
        after = re.search(r"</svg>([0-9.]+)", chunk)
        print("svg number", after.group(1) if after else None)

    # Search for price field near netuid 15 in escaped json
    for m in re.finditer(r'\\"netuid\\":15', blob):
        seg = blob[m.start() : m.start() + 600]
        if "price" in seg or "registration" in seg:
            print("seg", seg[:400])
            break

    # All unique registration costs for netuid 15
    pairs = re.findall(
        r'\\"netuid\\":15,\\"registration_cost\\":\\"(\d+)\\"',
        blob,
    )
    if not pairs:
        pairs = re.findall(
            r'\\"registration_cost\\":\\"(\d+)\\",\\"netuid\\":15',
            blob,
        )
    print("netuid15 pairs", len(pairs))
    if pairs:
        latest = pairs[-1]
        print("latest rao", latest, "tao", rao_to_tao(latest))

    # price in pool data
    pool = re.findall(
        r'\\"netuid\\":15[^}]{0,500}?\\"price\\":\\"([0-9.eE+-]+)\\"',
        blob,
    )
    print("pool prices", pool[:5])


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), timeout=90))
