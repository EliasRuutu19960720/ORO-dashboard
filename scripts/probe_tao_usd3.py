import re

import httpx

t = httpx.get(
    "https://taostats.io/subnets/15/registration",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
).text

# unescaped price fields
for pat in [
    r'"price":"([0-9.]+)"',
    r'\\"price\\":\\"([0-9.]+)\\"',
]:
    found = re.findall(pat, t[:500000])
    print(pat, "first10", found[:10], "count", len(found))

# TAO header - look for price near market cap header
idx = t.find("Market Cap")
print("market cap idx", idx)
if idx > 0:
    print(t[idx - 500 : idx + 500][:800])

# registration cost parse test
from app.taostats_client import _parse_registration_cost_tao, _parse_alpha_price

print("alpha", _parse_alpha_price(t))
print("reg", _parse_registration_cost_tao(t))
