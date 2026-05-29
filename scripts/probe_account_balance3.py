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

# Find account summary JSON near rank
idx = t.find('"rank":44187')
print("idx", idx)
if idx >= 0:
    # walk back to {
    start = t.rfind("{", max(0, idx - 500), idx)
    # walk forward to matching close - crude: find next 800 chars
    snippet = t[start : idx + 800]
    print(snippet)

# Try to find all JSON objects containing balance_free for this address
for m in re.finditer(r'\{"[^"]*balance_free[^"]*":"[0-9]+"', t):
    print("obj start", m.group()[:100])

# broader pattern - account object
pat = re.compile(
    r'\{"address":\{[^}]+\},"network":"finney"[^}]*"rank":\d+[^}]*"balance_free":"(\d+)"[^}]*"balance_staked":"(\d+)"[^}]*"balance_staked_alpha_as_tao":"(\d+)"[^}]*"balance_staked_root":"(\d+)"[^}]*"root_claim_type":"[^"]*"[^}]*"balance_liquidity":"(\d+)"[^}]*"balance_reserved":"(\d+)"[^}]*"balance_total":"(\d+)"[^}]*"balance_total_usd":"([^"]+)"[^}]*"balance_change_24h":"([^"]+)"[^}]*"balance_change_24h_usd":"([^"]+)"[^}]*"balance_change_24h_percent":"([^"]+)"'
)
m = pat.search(t)
if m:
    print("MATCH groups", m.groups())
else:
    # simpler search
    m2 = re.search(r'"balance_total":"(\d+)"', t)
    print("balance_total", m2.group(1) if m2 else None)
    for key in [
        "balance_free",
        "balance_staked",
        "balance_staked_alpha_as_tao",
        "balance_staked_root",
        "balance_liquidity",
        "balance_reserved",
        "balance_total",
        "balance_total_usd",
        "balance_change_24h",
        "balance_change_24h_usd",
        "balance_change_24h_percent",
        "rank",
    ]:
        m3 = re.search(rf'"{key}":"([^"]+)"', t)
        m4 = re.search(rf'"{key}":(\d+)', t)
        val = m3.group(1) if m3 else (m4.group(1) if m4 else None)
        print(key, val)

# Parse from __next_f chunks
chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:\\.|[^"\\])*)"\]\)', t)
print("chunks2", len(chunks))
for i, c in enumerate(chunks):
    u = c.encode("utf-8").decode("unicode_escape", errors="ignore")
    if "balance_free" in u and addr[:8] in u:
        print("CHUNK", i, u[:1500])
