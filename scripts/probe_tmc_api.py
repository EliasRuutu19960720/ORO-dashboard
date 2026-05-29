import json
import re

import httpx

# try common tmc api patterns
bases = [
    "https://api.taomarketcap.com",
    "https://taomarketcap.com/api",
]
paths = [
    "/subnets/15/registrations",
    "/v1/subnets/15/registrations",
    "/api/subnets/15/registrations",
]
for base in bases:
    for path in paths:
        url = base + path
        try:
            r = httpx.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
            print(url, r.status_code, r.text[:120])
        except Exception as e:
            print(url, e)

# search html for api url
t = httpx.get(
    "https://taomarketcap.com/subnets/15/registration",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
).text
for m in re.finditer(r"https://[a-zA-Z0-9./_-]+registration[a-zA-Z0-9./_-]*", t):
    print("url", m.group(0)[:100])
