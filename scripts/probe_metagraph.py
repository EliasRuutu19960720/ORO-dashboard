"""Probe TaoStats metagraph page for parseable emission data."""
from __future__ import annotations

import json
import re
from pathlib import Path

HTML = Path(__file__).with_name("_metagraph.html")
t = HTML.read_text(encoding="utf-8", errors="ignore")
print("len", len(t))
for pat in ["emission", "hotkey", "incentive", "metagraph", "neuron"]:
    print(pat, t.lower().count(pat.lower()))

chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:\\.|[^"\\])*)"\]\)', t)
print("chunks", len(chunks))
for i, ch in enumerate(chunks):
    text = ch.encode("utf-8").decode("unicode_escape", errors="ignore")
    if "emission" in text.lower() and "hotkey" in text.lower():
        print("chunk", i, "len", len(text))
        for kw in ["emission", "incentive", "hotkey", "uid"]:
            pos = text.lower().find(kw)
            if pos >= 0:
                print(" ", kw, text[max(0, pos - 40) : pos + 120][:160])
        # try find json array of neurons
        for needle in ['"hotkey"', '"emission"']:
            if needle in text:
                start = text.find('{"uid"')
                if start < 0:
                    start = text.find('{"hotkey"')
                if start >= 0:
                    print("json start sample:", text[start : start + 300])
        break
else:
    urls = re.findall(r"https://[^\"\\]+metagraph[^\"\\]*", t)
    print("urls", urls[:8])
    m = re.search(r'"emission[^"]{0,20}":[^,]{0,80}', t)
    print("raw", m.group(0)[:120] if m else "none")

# Try taostats API patterns in page
for pat in [
    r"/api/[^\"\\]+metagraph[^\"\\]*",
    r"metagraph[^\"\\]{0,40}api",
]:
    found = re.findall(pat, t, re.I)
    if found:
        print("api pat", pat, found[:5])
