import re

import httpx

from app.taostats_client import TAOSTATS_PAGE, _parse_sn15_registration_cost_tao

t = httpx.get(TAOSTATS_PAGE, headers={"User-Agent": "x"}, timeout=60).text
needle = '\\"netuid\\":15'
idx = t.find(needle)
print("idx", idx)
seg = t[idx : idx + 3000]
patterns = [
    r'\\"neuron_registration_cost\\":\\"([0-9]+)\\"',
    r"neuron_registration_cost",
]
for pat in patterns:
    m = re.search(pat, seg)
    print(pat, "->", m.group(0)[:60] if m else None)

print("parse", _parse_sn15_registration_cost_tao(t))
