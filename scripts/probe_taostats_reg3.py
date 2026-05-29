import json
import re

import httpx

url = "https://taostats.io/subnets/15/registration"
t = httpx.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60).text

# RSC flight data chunks
chunks = re.findall(r'self\.__next_f\.push\(\[1,"([^"]{200,})"\]\)', t)
print("chunks", len(chunks))
for i, c in enumerate(chunks[:5]):
    unescaped = c.encode().decode("unicode_escape", errors="ignore")
    if "hotkey" in unescaped.lower() or "timestamp" in unescaped.lower():
        print("chunk", i, unescaped[:400])

# search for registration list pattern
for m in re.finditer(r'"timestamp":"(\d{4}-\d{2}-\d{2}[^"]+)"', t):
    start = max(0, m.start() - 200)
    snippet = t[start : m.start() + 80]
    if "5" in snippet and "hotkey" in snippet.lower():
        print(snippet[-180:])
        break
