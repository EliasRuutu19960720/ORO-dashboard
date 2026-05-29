import re

import httpx

url = "https://taostats.io/subnets/15/registration"
t = httpx.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60).text
for pat in [
    r"registeredAt",
    r"Registered \(UTC\)",
    r"deregistered",
    r"neuron/registration",
    r'"hotkey":\s*"5',
]:
    m = re.search(pat, t, re.I)
    print(pat, "found" if m else "no", m.start() if m else "")

# sample hotkey with timestamp pattern
m = re.findall(
    r'(5[A-HJ-NP-Za-km-z1-9]{46,48})[^5]{0,200}?(\d{4}-\d{2}-\d{2}T[\d:.]+Z)',
    t[:500000],
)
print("pairs", len(m))
if m:
    print(m[:3])
