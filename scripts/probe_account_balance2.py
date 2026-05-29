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

for needle in ["2.517", "44187", "2.296801", "0.220442", "0.13", "5.38", "700.52", "24h Balance", "Rank #"]:
    idx = t.find(needle)
    print(needle, idx)
    if idx >= 0:
        print(t[max(0, idx - 150) : idx + 200])
        print("---")

# next_f patterns
for pat in [
    r"self\.__next_f\.push",
    r"__NEXT_DATA__",
    r"totalBalance",
    r"balanceChange",
    r"accountRank",
]:
    print(pat, len(re.findall(pat, t)))

# find script with 2.517
m = re.search(r"2\.517[0-9]+", t)
if m:
    print("match ctx", t[m.start() - 200 : m.end() + 400])

# escaped json patterns
for key in [
    "total_balance",
    "balance_tao",
    "free_balance",
    "alpha_balance",
    "rank",
    "balance_change",
    "change_24h",
    "usd_value",
    "delegated",
]:
    esc = f'\\"{key}\\"'
    print(key, t.count(esc))
