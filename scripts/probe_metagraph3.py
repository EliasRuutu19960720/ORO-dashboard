import json
import re
from pathlib import Path

t = Path(__file__).with_name("_metagraph.html").read_text(encoding="utf-8", errors="ignore")
chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:\\.|[^"\\])*)"\]\)', t)
text = chunks[40].encode("utf-8").decode("unicode_escape", errors="ignore")
pos = text.find('"data":[{')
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
RAO = 1_000_000_000
for hk in [
    "5E2LP6EnZ54m3wS8s1yPvD5c3xo71kQroBw7aUVK32TKeZ5u",
    "5Et5W6p3PAccH2cA5KwgKPMsPMFtCDYrDx4BXz8RkxpAoFFj",
]:
    for r in data:
        if r.get("hotkey", {}).get("ss58") == hk:
            em = int(r["emission"]) / RAO
            dr = int(r.get("daily_reward") or 0) / RAO
            print(hk[:8], "uid", r["uid"], "incentive", r["incentive"], "emission_tao", em, "daily_reward", dr)
            break
