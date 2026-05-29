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
    data = q.get("state", {}).get("data")
    if not isinstance(data, (dict, list)):
        continue
    blob = json.dumps(data)
    if "registration" in blob.lower() or "dereg" in blob.lower() or "hotkey" in blob.lower():
        print("=== query", i, qk)
        if isinstance(data, dict):
            print(" keys", list(data.keys())[:20])
            if "results" in data and data["results"]:
                print(" first keys", list(data["results"][0].keys())[:25])
                print(json.dumps(data["results"][0], indent=2)[:800])
        elif isinstance(data, list) and data:
            print(" list len", len(data))
            if isinstance(data[0], dict):
                print(" first keys", list(data[0].keys())[:25])
