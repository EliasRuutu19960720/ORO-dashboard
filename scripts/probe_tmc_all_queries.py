import json
import re

import httpx

t = httpx.get(
    "https://taomarketcap.com/subnets/15/registration",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
).text
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
d = json.loads(m.group(1))
qs = d["props"]["pageProps"]["dehydratedState"]["queries"]
for i, q in enumerate(qs):
    qk = q.get("queryKey")
    print("===", i, qk)
    data = q.get("state", {}).get("data")
    if isinstance(data, dict):
        print(" keys", list(data.keys())[:15])
        if "results" in data and data["results"]:
            print(" first", json.dumps(data["results"][0])[:500])
