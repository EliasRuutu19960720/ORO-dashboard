import re

import httpx

url = "https://taomarketcap.com/subnets/15/registration?query=187"
r = httpx.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60, follow_redirects=True)
print("status", r.status_code, "len", len(r.text))
t = r.text

for term in [
    "Registration cost",
    "registration_cost",
    "registrationCost",
    "__NEXT_DATA__",
    "self.__next_f",
]:
    print(term, t.count(term))

# Next data
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
if m:
    import json

    data = json.loads(m.group(1))
    blob = json.dumps(data)[:5000]
    print("next sample", blob[:2000])

# registration cost text near label
i = t.find("Registration cost")
if i >= 0:
    print("chunk", t[i : i + 2000][:2000])

# numbers after registration cost
for pat in [
    r"Registration cost[^<]{0,200}?([0-9]+\.[0-9]+)",
    r'"registrationCost":\s*([0-9.eE+-]+)',
    r'registration_cost\\":\\"([^"\\]+)\\"',
    r'\\"burn\\":\\"(\d+)\\"',
]:
    hits = re.findall(pat, t, re.I)
    print(pat, hits[:5])

# api routes in page
for m in re.finditer(r"/api/[a-zA-Z0-9_/-]+registration[a-zA-Z0-9_/-]*", t):
    print("api path", m.group(0)[:80])
