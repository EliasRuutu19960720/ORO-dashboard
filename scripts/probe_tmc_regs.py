import json
import re

import httpx

t = httpx.get(
    "https://taomarketcap.com/subnets/15/registration?query=187",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
).text
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
d = json.loads(m.group(1))
blob = json.dumps(d)
# find keys with uid and hotkey together
for needle in ["To be Removed", "Registered UIDs", "registrations", "neuron_regs", "deregistration"]:
    print(needle, needle.lower() in blob.lower())

qs = d["props"]["pageProps"]["dehydratedState"]["queries"]
for i, q in enumerate(qs):
    key = q.get("queryKey") or q.get("state", {}).get("data", {})
    print("q", i, str(key)[:120] if not isinstance(key, dict) else list(key.keys())[:8])
    data = q.get("state", {}).get("data")
    if isinstance(data, dict) and "results" in data:
        for row in data["results"][:3]:
            if isinstance(row, dict) and ("uid" in row or "hotkey" in str(row).lower()):
                print(" row", json.dumps(row)[:350])
