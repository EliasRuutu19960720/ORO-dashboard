import re

import httpx

r = httpx.get(
    "https://taostats.io/subnets/15/registration",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=60,
)
t = r.text

# alpha
m = re.search(r"([0-9]+\.[0-9]+)\s*·\s*SN15", t)
print("alpha", m.group(1) if m else None)

# registration near latest label — small window only
i = t.find("Latest Registration Cost")
if i >= 0:
    chunk = t[i : i + 4000]
    m2 = re.search(r"</svg>([0-9.]+)", chunk)
    print("latest reg display", m2.group(1) if m2 else None)

# find last occurrence of netuid 15 + registration_cost in escaped json (linear scan)
last = None
needle = '\\"netuid\\":15'
pos = 0
while True:
    idx = t.find(needle, pos)
    if idx < 0:
        break
    seg = t[idx : idx + 120]
    m3 = re.search(r'registration_cost\\":\\"(\d+)\\"', seg)
    if m3:
        last = m3.group(1)
    pos = idx + len(needle)
print("last reg rao near netuid15", last)
if last:
    print("tao", int(last) / 1e9)

# registration_cost within 200 chars after netuid 15
regs = []
pos = 0
while True:
    idx = t.find('\\"netuid\\":15', pos)
    if idx < 0:
        break
    seg = t[idx : idx + 250]
    m3 = re.search(r'registration_cost\\":\\"(\d+)\\"', seg)
    if m3:
        regs.append(m3.group(1))
    pos = idx + 8
print("reg costs count", len(regs), "last3", regs[-3:])
if regs:
    print("last tao", int(regs[-1]) / 1e9)

# Settings panel Registration Cost
i2 = t.find("Registration Cost</span>")
if i2 >= 0:
    c2 = t[i2 : i2 + 2000]
    m4 = re.search(r"</svg>([0-9.]+)", c2)
    print("settings reg", m4.group(1) if m4 else None)

# sample first registration_cost in page
m5 = re.search(r'registration_cost\\":\\"(\d+)\\"', t)
if m5:
    print("first reg rao", m5.group(1), "tao", int(m5.group(1)) / 1e9)
    ctx = t[max(0, m5.start() - 120) : m5.start() + 80]
    print("ctx", ctx)

# search for netuid and 15 separately
for pat in [r'\\"netuid\\":\s*15', r'"netuid":15', r'netuid.:15']:
    print(pat, len(re.findall(pat, t)))

for term in ["burn", "min_burn", "recycle", "reg_cost", "registration_burn"]:
    print(term, t.count(term))

# find subnet registration cost chart data - look for arrays of small tao values
i3 = t.find("Subnet Registration Data")
if i3 >= 0:
    print("reg data chunk", t[i3 : i3 + 500][:500])

# bot gate token in page?
for pat in [r"BOT_GATE", r"bot.?gate", r"cf_clearance", r"__cf", r"authorization"]:
    if pat.lower() in t.lower() or re.search(pat, t, re.I):
        print("found pattern", pat)

tokens = re.findall(r"bot[_-]?gate[_-]?token['\":\s]+([A-Za-z0-9._-]{20,})", t, re.I)
print("tokens", tokens[:3])

# min_burn near netuid 15
pos = 0
burns = []
while True:
    idx = t.find('\\"netuid\\":15', pos)
    if idx < 0:
        break
    seg = t[idx : idx + 400]
    for key in ["min_burn", "burn", "registration_cost", "recycle"]:
        mb = re.search(rf'\\"{key}\\":\\"(\d+)\\"', seg)
        if mb:
            burns.append((key, mb.group(1)))
    pos = idx + 8
print("burns near 15", burns[:10])

# search min_burn globally for subnet
mb_all = re.findall(r'min_burn\\":\\"(\d+)\\"', t)
print("min_burn count", len(mb_all), "sample", mb_all[:5])

# pool price near netuid 15
idx = t.find('\\"netuid\\":15')
while idx >= 0:
    seg = t[idx : idx + 800]
    mp = re.search(r'\\"price\\":\\"([0-9.eE+-]+)\\"', seg)
    if mp:
        print("pool price", mp.group(1))
        break
    idx = t.find('\\"netuid\\":15', idx + 1)
