import re

import httpx

t = httpx.get(
    "https://taostats.io/subnets/15/registration",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
).text

for label in ["Latest Registration Cost", "Registration Cost"]:
    i = t.find(label)
    print("===", label, "idx", i)
    if i < 0:
        continue
    chunk = t[i : i + 8000]
    nums = re.findall(r"</svg>([0-9.]+)", chunk)
    print("svg nums", nums[:10])
    # chart data arrays
    costs = re.findall(r'registration_cost\\":\\"(\d+)\\"', chunk)
    print("reg costs in chunk", len(costs), costs[-5:] if costs else None)
    # look for tao formatted
    tao_nums = re.findall(r"([0-9]+\.[0-9]{2,6})", chunk[:2000])
    print("decimals near label", tao_nums[:15])
