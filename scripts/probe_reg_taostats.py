import re

import httpx

t = httpx.get(
    "https://taostats.io/subnets/15/registration",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
).text

for label in ("Latest Registration Cost", "Registration Cost"):
    idx = t.find(label)
    print(label, "idx", idx)
    if idx < 0:
        continue
    chunk = t[idx : idx + 8000]
    matches = list(re.finditer(r"</svg>([0-9.]+)", chunk))
    print("  svg matches", [m.group(1) for m in matches[:5]])
    # other patterns
    for pat in [
        r"τ\s*([0-9.]+)",
        r"\\\\\"([0-9.]+)\\\\\"",
        r"([0-9]+\.[0-9]{4})",
    ]:
        ms = re.findall(pat, chunk[:2000])
        print(" ", pat, ms[:8])
