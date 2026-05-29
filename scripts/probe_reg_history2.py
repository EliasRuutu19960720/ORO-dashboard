import json
import re
from collections import Counter

import httpx

url = "https://taomarketcap.com/subnets/15/registration"
t = httpx.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60).text
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
d = json.loads(m.group(1))
qs = d["props"]["pageProps"]["dehydratedState"]["queries"]
results = qs[2]["state"]["data"]["results"]
funcs = Counter(r.get("function") for r in results)
print("functions", funcs.most_common(20))
for r in results:
    fn = r.get("function") or ""
    if "reg" in fn.lower() or "neuron" in fn.lower():
        print(json.dumps(r, indent=2)[:600])
        print("---")
