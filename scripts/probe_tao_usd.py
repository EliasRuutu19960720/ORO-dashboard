import re

import httpx

urls = [
    "https://taostats.io/subnets/15/registration",
    "https://taostats.io/",
]
for url in urls:
    t = httpx.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60).text
    print("===", url, "len", len(t))
    for pat in [
        r"\$([0-9]{2,3}\.[0-9]{2})",
        r"taoPrice",
        r"price_usd",
        r'"priceUsd"',
        r'"usd"',
        r"TAO",
    ]:
        m = re.search(pat, t[:800000], re.I)
        print(pat, m.group(0)[:80] if m else None)

    # first dollars near start of page
    dollars = re.findall(r"\$([0-9]{1,4}\.[0-9]{2})", t[:200000])
    print("first dollars", dollars[:10])
