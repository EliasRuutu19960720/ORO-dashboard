import re

import httpx

with httpx.Client(follow_redirects=True, timeout=60) as c:
    r = c.get(
        "https://taostats.io/subnets/15/registration",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    print("cookies", list(c.cookies.keys()))
    for name, val in c.cookies.items():
        print(" ", name, val[:40] if val else val)

    for path in [
        "/api/dtao/pool/latest/v1?netuid=15",
        "/api/subnet/registration_cost/latest/v1?netuid=15",
    ]:
        rr = c.get(
            "https://taostats.io" + path,
            headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
        )
        print(path, rr.status_code, rr.text[:300])

    t = r.text
    for pat in [
        r"botGateToken",
        r"bot_gate",
        r"x-bot",
        r"X-Bot",
    ]:
        if re.search(pat, t, re.I):
            print("html has", pat)
    # extract token-like strings near bot
    for m in re.finditer(r"bot", t, re.I):
        if m.start() > 0:
            snippet = t[m.start() : m.start() + 80]
            if "token" in snippet.lower() or "gate" in snippet.lower():
                print("snippet", snippet[:80])
                break
