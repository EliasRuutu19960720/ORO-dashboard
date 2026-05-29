import re

import httpx

t = httpx.get(
    "https://taostats.io/subnets/15/registration",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
).text

RAO = 1_000_000_000

# subnet 15 block with neuron_registration_cost
idx = t.find('\\"netuid\\":15')
print("netuid15 count", t.count('\\"netuid\\":15'))
while idx >= 0:
    seg = t[idx : idx + 2500]
    m = re.search(r'\\"neuron_registration_cost\\":\\"([0-9]+)\\"', seg)
    if m:
        print("at", idx, "cost", int(m.group(1)) / RAO)
    idx = t.find('\\"netuid\\":15', idx + 1)
    if idx > 200000:
        break

# minimum_burn / registration in settings query
for label in ("minimum_burn", "min_burn", "recycled_for_reg"):
    i = t.find(label)
    print(label, i)
