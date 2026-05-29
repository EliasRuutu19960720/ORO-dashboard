import json
import re

import httpx

hk = "5EF9gD3SXHCwpd2bx3SFYQbDL9piEQFRUEu4jniXJm7VUYLU"
t = httpx.get(
    f"https://taostats.io/account/{hk}",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=120,
).text

# RSC flight chunks
chunks = re.findall(r'self\.__next_f\.push\(\[1,"([^"]{100,})"\]\)', t)
print("chunks", len(chunks))
for i, c in enumerate(chunks):
    unescaped = c.encode("utf-8").decode("unicode_escape", errors="ignore")
    if "netuid" in unescaped and ("15" in unescaped or "registration" in unescaped.lower()):
        if hk[:10] in unescaped or "deregist" in unescaped.lower():
            print("=== chunk", i, unescaped[:800])

# direct search for registration events with netuid 15
for m in re.finditer(r'"netuid":\s*15', t):
    sn = t[max(0, m.start() - 120) : m.start() + 200]
    if "timestamp" in sn or "registration" in sn.lower():
        print("---", sn)
