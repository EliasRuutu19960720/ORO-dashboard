import json
import re

import httpx

url = "https://taostats.io/subnets/15/registration"
t = httpx.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60).text
print("len", len(t))
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
if m:
    d = json.loads(m.group(1))
    blob = json.dumps(d)
    for key in ("registration", "deregist", "hotkey", "Registered"):
        print(key, key.lower() in blob.lower())
    # find registration arrays
    if "neuron" in blob.lower():
        idx = blob.lower().find("neuron")
        print(blob[idx : idx + 500])
