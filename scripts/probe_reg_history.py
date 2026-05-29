import json
import re

import httpx

url = "https://taomarketcap.com/subnets/15/registration"
t = httpx.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60).text
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
d = json.loads(m.group(1))
qs = d["props"]["pageProps"]["dehydratedState"]["queries"]
for i, q in enumerate(qs):
    st = q.get("state", {}).get("data") or {}
    if not isinstance(st, dict):
        continue
    print(i, list(st.keys())[:12])
    if "results" in st and st["results"]:
        print(" sample", json.dumps(st["results"][0])[:400])
