import json
import re

import httpx

addr = "5FpctiJuen1Y12E79A8VU5w6wkZyTfRFoFoCMCdpmHietnw9"
url = f"https://taostats.io/account/{addr}"
t = httpx.get(
    url,
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=120,
    follow_redirects=True,
).text
print("len", len(t))

# Try taostats API endpoints
api_key = __import__("os").environ.get("TAOSTATS_API_KEY", "")
headers = {"User-Agent": "SN15-ORO-Dashboard/1.0"}
if api_key:
    headers["Authorization"] = api_key

for ep in [
    f"https://api.taostats.io/api/account/latest/v1?address={addr}",
    f"https://api.taostats.io/api/account/balance/latest/v1?address={addr}",
    f"https://api.taostats.io/api/account/balance/v1?address={addr}",
    f"https://api.taostats.io/api/wallet/latest/v1?address={addr}",
]:
    try:
        r = httpx.get(ep, headers=headers, timeout=30)
        print(ep, r.status_code, r.text[:300])
    except Exception as e:
        print(ep, "ERR", e)

chunks = re.findall(r'self\.__next_f\.push\(\[1,"([^"]{200,})"\]\)', t)
print("chunks", len(chunks))
for i, c in enumerate(chunks):
    u = c.encode("utf-8").decode("unicode_escape", errors="ignore")
    low = u.lower()
    if any(k in low for k in ("balance", "rank", "breakdown", "delegated", "24h")):
        if "2.5" in u or "441" in u or "balance" in low:
            print("=== chunk", i)
            print(u[:1200])
            print("---")

# Search embedded JSON keys
for m in re.finditer(r'\\"total_balance\\":\\"([^\\"]+)\\"', t):
    print("total_balance", m.group(1))
for m in re.finditer(r'\\"balance\\":\\"([^\\"]+)\\"', t):
    print("balance", m.group(1)[:20])
