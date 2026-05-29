import json
import re

import httpx

RAO = 1_000_000_000
addr = "5FpctiJuen1Y12E79A8VU5w6wkZyTfRFoFoCMCdpmHietnw9"
url = f"https://taostats.io/account/{addr}"
t = httpx.get(
    url,
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=120,
    follow_redirects=True,
).text

chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:\\.|[^"\\])*)"\]\)', t)
for i, c in enumerate(chunks):
    u = c.encode("utf-8").decode("unicode_escape", errors="ignore")
    if addr[:12] in u and "balance_total" in u:
        # extract first account object
        m = re.search(r'\{"address":\{"ss58":"' + re.escape(addr) + r'"[^}]+\}[^}]*?"rank":\d+.*?"alpha_balances":\[', u)
        if not m:
            continue
        start = u.find('{"address":{"ss58":"' + addr)
        depth = 0
        end = start
        for j in range(start, len(u)):
            if u[j] == "{":
                depth += 1
            elif u[j] == "}":
                depth -= 1
                if depth == 0:
                    end = j + 1
                    break
        obj = json.loads(u[start:end])
        print(json.dumps(obj, indent=2)[:4000])
        total = int(obj["balance_total"]) / RAO
        total_ago = int(obj["balance_total_24hr_ago"]) / RAO
        change = total - total_ago
        pct = (change / total_ago * 100) if total_ago else 0
        print("computed total", total, "change", change, "pct", pct)
        break

# USD from rendered HTML text near balance
for m in re.finditer(r"\$([0-9]+\.[0-9]{2})", t):
    pass
# find 700.52 pattern - search balance_total area in HTML text content
idx = t.find("Rank #44187")
print("rank area", t[idx : idx + 1200])
