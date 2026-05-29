import json
import re

import httpx

t = httpx.get(
    "https://taostats.io/subnets/15/registration",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
).text

RAO = 1_000_000_000

# neuron_registration_cost in page json
for m in re.finditer(r'\\"neuron_registration_cost\\":\\"([0-9]+)\\"', t):
    v = int(m.group(1)) / RAO
    print("neuron_registration_cost", v)

for m in re.finditer(r'\\"registration_cost\\":\\"([0-9]+)\\"', t):
    v = int(m.group(1)) / RAO
    print("registration_cost", v)

# Settings panel Registration Cost - look for number-flow after label
idx = t.find("Registration Cost</p>")
if idx < 0:
    idx = t.find("Registration Cost<button")
print("settings idx", idx)
if idx >= 0:
    chunk = t[idx : idx + 3000]
    # τ 0.1528 pattern in text
    m = re.search(r">\s*0\.([0-9]{4})", chunk)
    print("after label", m.group(0) if m else "none")
    # all 0.xxxx in chunk
    print("floats", re.findall(r"0\.[0-9]{4}", chunk)[:15])

idx2 = t.find("Latest Registration Cost")
print("latest idx", idx2)
if idx2 >= 0:
    chunk2 = t[idx2 : idx2 + 5000]
    print("latest floats", re.findall(r"0\.[0-9]{4}", chunk2)[:20])
    # search for t symbol values
    for m in re.finditer(r"([0-9]+\.[0-9]{4})", chunk2):
        val = float(m.group(1))
        if 0.1 < val < 0.35:
            print("candidate", val)
