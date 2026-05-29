import json
import re

import httpx

t = httpx.get(
    "https://taostats.io/subnets/15/registration",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
).text

# RSC chunks
chunks = re.findall(r'self\.__next_f\.push\(\[1,"([^"]{50,})"\]\)', t)
print("chunks", len(chunks))
for i, c in enumerate(chunks):
    u = c.encode("utf-8").decode("unicode_escape", errors="ignore")
    if "259" in u or "price" in u.lower() and "tao" in u.lower():
        if re.search(r"[0-9]{2,3}\.[0-9]{2}", u):
            print("chunk", i, u[:500])

# search escaped json prices
for m in re.finditer(r'\\"price\\":\\"([0-9.]+)\\"', t[:3000000]):
    print("price", m.group(1))
    break

for label in ["259.67", "259", "marketCap", "tao_price", "subtensorPrice"]:
    idx = t.find(label)
    print(label, idx)
    if idx >= 0:
        print(t[idx - 80 : idx + 120])

# try __NEXT_DATA__
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
if m:
    d = json.loads(m.group(1))
    blob = json.dumps(d)
    for needle in ["259", "price", "usd", "USD"]:
        if needle in blob:
            print("next_data has", needle)
