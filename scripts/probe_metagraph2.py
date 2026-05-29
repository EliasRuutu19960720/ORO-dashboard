"""Extract sample metagraph neurons from TaoStats HTML chunk."""
from __future__ import annotations

import json
import re
from pathlib import Path

HTML = Path(__file__).with_name("_metagraph.html")
t = HTML.read_text(encoding="utf-8", errors="ignore")
chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:\\.|[^"\\])*)"\]\)', t)
text = chunks[40].encode("utf-8").decode("unicode_escape", errors="ignore")

# Find paginated data block for netuid 15
idx = text.find('"netuid":15')
print("first netuid15 at", idx)
start = text.rfind('{"hotkey"', 0, idx)
depth = 0
end = start
for i in range(start, min(len(text), start + 5000)):
    ch = text[i]
    if ch == "{":
        depth += 1
    elif ch == "}":
        depth -= 1
        if depth == 0:
            end = i + 1
            break
obj = json.loads(text[start:end])
print(json.dumps(obj, indent=2)[:2500])

# Extract all netuid 15 hotkeys with emission from data array
pos = text.find('"data":[{')
if pos >= 0:
    arr_start = text.find("[", pos)
    depth = 0
    arr_end = arr_start
    for i in range(arr_start, len(text)):
        ch = text[i]
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                arr_end = i + 1
                break
    data = json.loads(text[arr_start:arr_end])
    sn15 = [r for r in data if r.get("netuid") == 15]
    print("total rows", len(data), "sn15", len(sn15))
    # top by incentive
    def f(x, k):
        try:
            return float(x.get(k) or 0)
        except (TypeError, ValueError):
            return 0.0

    top = sorted(sn15, key=lambda r: f(r, "incentive"), reverse=True)[:5]
    for r in top:
        hk = r.get("hotkey", {}).get("ss58", "")
        print(
            "uid", r.get("uid"),
            "incentive", r.get("incentive"),
            "emission", r.get("emission"),
            "daily_reward", r.get("daily_reward"),
            "dividends", r.get("dividends"),
            hk[:12],
        )
