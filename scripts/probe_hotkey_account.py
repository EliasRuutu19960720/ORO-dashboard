import json
import re

import httpx

hk = "5EF9gD3SXHCwpd2bx3SFYQbDL9ptEQFRUEu4jmXJm7VUYLU"
urls = [
    f"https://taomarketcap.com/account/{hk}",
    f"https://taostats.io/account/{hk}",
]
for url in urls:
    try:
        t = httpx.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30).text
        print(url, "status len", len(t))
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
        if m:
            d = json.loads(m.group(1))
            blob = json.dumps(d).lower()
            for needle in (
                "registration",
                "deregistration",
                "registered_at",
                "block_time",
                "subnet 15",
            ):
                print(" ", needle, needle in blob)
    except Exception as exc:
        print(url, "err", exc)
