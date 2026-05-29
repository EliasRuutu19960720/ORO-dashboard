"""Scrape SN15 subnet metagraph from TaoStats for per-hotkey alpha emission."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

NETUID = 15
RAO = 1_000_000_000
TAOSTATS_METAGRAPH_BASE = f"https://taostats.io/subnets/{NETUID}/metagraph"
USER_AGENT = "SN15-ORO-Dashboard/1.0 (metagraph)"


def _fmt_alpha(value: float, *, places: int = 5) -> str:
    text = f"{value:.{places}f}".rstrip("0").rstrip(".")
    return text or "0"


def _extract_sn15_rows(html: str) -> list[dict[str, Any]]:
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:\\.|[^"\\])*)"\]\)', html)
    best: list[dict[str, Any]] = []
    for chunk in chunks:
        text = chunk.encode("utf-8").decode("unicode_escape", errors="ignore")
        if '"data":[{' not in text or '"emission"' not in text:
            continue
        pos = text.find('"data":[{')
        arr_start = text.find("[", pos)
        if arr_start < 0:
            continue
        depth = 0
        arr_end = arr_start
        for idx in range(arr_start, len(text)):
            ch = text[idx]
            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    arr_end = idx + 1
                    break
        if arr_end <= arr_start:
            continue
        try:
            data = json.loads(text[arr_start:arr_end])
        except json.JSONDecodeError:
            continue
        if not isinstance(data, list):
            continue
        sn15 = [row for row in data if row.get("netuid") == NETUID]
        if len(sn15) > len(best):
            best = sn15
    return best


def _build_by_hotkey(
    rows: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], int | None, str | None]:
    by_hotkey: dict[str, dict[str, Any]] = {}
    block_number: int | None = None
    timestamp: str | None = None
    for row in rows:
        hk_obj = row.get("hotkey") or {}
        hk = hk_obj.get("ss58") if isinstance(hk_obj, dict) else None
        if not hk:
            continue
        emission_rao = int(row.get("emission") or 0)
        emission_alpha = emission_rao / RAO
        daily_rao = int(row.get("daily_reward") or 0)
        try:
            incentive = float(row.get("incentive") or 0)
        except (TypeError, ValueError):
            incentive = 0.0
        if block_number is None and row.get("block_number") is not None:
            block_number = int(row["block_number"])
        if timestamp is None and row.get("timestamp"):
            timestamp = str(row["timestamp"])
        by_hotkey[hk.lower()] = {
            "hotkey": hk,
            "uid": row.get("uid"),
            "emission_rao": emission_rao,
            "emission_alpha": emission_alpha,
            "emission": _fmt_alpha(emission_alpha),
            "incentive": incentive,
            "daily_reward_alpha": daily_rao / RAO,
            "daily_reward": _fmt_alpha(daily_rao / RAO, places=2),
        }
    return by_hotkey, block_number, timestamp


async def fetch_sn15_metagraph_emissions() -> dict[str, Any]:
    """Fetch hotkey -> alpha emission map from TaoStats SN15 metagraph."""
    url = f"{TAOSTATS_METAGRAPH_BASE}?order=incentive:desc&limit=256"
    async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
        response = await client.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
        )
        response.raise_for_status()
        html = response.text

    rows = _extract_sn15_rows(html)
    if not rows:
        raise RuntimeError("Could not parse SN15 metagraph from TaoStats page")

    by_hotkey, block_number, timestamp = _build_by_hotkey(rows)
    return {
        "netuid": NETUID,
        "by_hotkey": by_hotkey,
        "neuron_count": len(by_hotkey),
        "block_number": block_number,
        "timestamp": timestamp,
        "metagraph_url": url,
        "source": "taostats_scrape",
    }
