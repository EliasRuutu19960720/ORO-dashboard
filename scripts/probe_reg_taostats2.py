import re

import httpx

t = httpx.get(
    "https://taostats.io/subnets/15/registration",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
).text

for needle in ["0.1658", "0.1528", "0.2088", "registration_cost", "registrationCost"]:
    idx = t.find(needle)
    print(needle, idx)
    if idx >= 0:
        print(t[max(0, idx - 120) : idx + 120])

# search neuron registration cost in json
for m in re.finditer(r"registration[_ ]?cost", t, re.I):
    if m.start() < 500000:
        sn = t[m.start() : m.start() + 200]
        print("---", sn[:200])
        break

# Latest Registration Cost section - number-flow or aria-label
idx = t.find("Latest Registration Cost")
if idx >= 0:
    chunk = t[idx : idx + 15000]
    for m in re.finditer(r'aria-label="([0-9.]+)"', chunk):
        print("aria", m.group(1))
    for m in re.finditer(r"0\.[0-9]{4}", chunk):
        print("float", m.group(0))
