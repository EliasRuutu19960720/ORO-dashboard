import json
import re

import httpx

url = "https://taomarketcap.com/subnets/15/registration?query=187"
t = httpx.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60).text
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
data = json.loads(m.group(1))

# walk for keys containing reg, burn, cost
found = []


def walk(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            kl = k.lower()
            if any(x in kl for x in ("registration", "burn", "recycle", "cost", "price", "alpha")):
                if isinstance(v, (int, float, str)) and v != "":
                    found.append((p, v))
            if len(found) < 50:
                walk(v, p)
    elif isinstance(obj, list) and len(obj) < 30:
        for i, v in enumerate(obj):
            walk(v, f"{path}[{i}]")


walk(data)
for p, v in found[:40]:
    print(p, "=>", v)

# also search raw json string
blob = json.dumps(data)
for key in [
    "registration_cost",
    "registrationCost",
    "burn_cost",
    "recycle",
    "current_burn",
    "reg_cost",
]:
    i = blob.find(key)
    if i >= 0:
        print("raw", key, blob[i : i + 120])
