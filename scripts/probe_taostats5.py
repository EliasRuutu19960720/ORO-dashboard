import re

import httpx

t = httpx.get(
    "https://taostats.io/subnets/15/registration",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
).text

# widen search for netuid 15 blocks
pos = 0
n = 0
while n < 8:
    idx = t.find('\\"netuid\\":15', pos)
    if idx < 0:
        break
    seg = t[idx : idx + 1500]
    keys = re.findall(r'\\"([a-z_]+)\\":\\"([^"\\]{1,40})\\"', seg)
    interesting = [
        (k, v)
        for k, v in keys
        if any(x in k for x in ("burn", "price", "reg", "cost", "recycle", "min", "max"))
    ]
    if interesting:
        print(f"--- block {n} ---")
        for k, v in interesting[:15]:
            print(k, v)
    pos = idx + 8
    n += 1

# Settings metrics in HTML text
for label in ["Registration Cost", "Minimum Burn", "Maximum Burn", "Recycled for Reg"]:
    i = t.find(label)
    if i >= 0:
        chunk = t[i : i + 1200]
        nums = re.findall(r"</svg>([0-9.]+)", chunk)
        print(label, "nums", nums[:3])

burns = re.findall(r'\\"burn\\":\\"(\d+)\\"', t)
print("burn fields", len(burns), burns[:5], burns[-3:])

# hyperparams burn decode - search subnet hyperparameters blob
for key in ["burn", "difficulty", "registration_allowed"]:
    hits = re.findall(rf'\\"{key}\\":([^,\\}}]+)', t[:500000])
    print(key, "sample", hits[:5])

i = t.find("Recycled for Reg")
if i >= 0:
    chunk = t[i : i + 1500]
    print("recycled chunk nums", re.findall(r"</svg>([0-9.]+)", chunk))
    print("recycled text", re.findall(r"([0-9]+\.[0-9]+)", chunk[:400]))
