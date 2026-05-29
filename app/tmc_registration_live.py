"""Live TaoMarketCap SN15 registration '#' index (To be Removed table), refreshed every 2s."""

from __future__ import annotations

import asyncio
import copy
from datetime import datetime, timezone
from typing import Any

import httpx

from app.taomarketcap_client import (
    TMC_NEURONS_URL,
    USER_AGENT,
    _build_registration_maps,
)

REGISTRATION_INDEX_POLL_SECONDS = 2.0

_live: dict[str, Any] = {
    "by_hotkey": {},
    "by_uid": {},
    "total": 0,
    "fetched_at": None,
    "error": None,
}
_lock = asyncio.Lock()


async def _fetch_neuron_rows_live() -> list[dict[str, Any]]:
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(30.0, connect=10.0),
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    ) as client:
        response = await client.get(TMC_NEURONS_URL)
        response.raise_for_status()
        rows = response.json()
    return rows if isinstance(rows, list) else []


async def refresh_registration_index_live() -> dict[str, Any]:
    """Fetch TaoMarketCap neurons and rebuild the To be Removed '#' map."""
    rows = await _fetch_neuron_rows_live()
    uid_by_hotkey, index_by_hotkey, index_total, _neuron_total = _build_registration_maps(rows)

    by_uid: dict[int, int] = {}
    for hk, idx in index_by_hotkey.items():
        uid = uid_by_hotkey.get(hk)
        if uid is not None:
            by_uid[int(uid)] = int(idx)

    payload = {
        "by_hotkey": index_by_hotkey,
        "by_uid": by_uid,
        "uid_by_hotkey": uid_by_hotkey,
        "total": index_total,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "error": None,
    }
    async with _lock:
        _live.clear()
        _live.update(payload)
    return payload


def get_live_registration_index() -> dict[str, Any]:
    async def _read() -> dict[str, Any]:
        async with _lock:
            return copy.deepcopy(_live)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return copy.deepcopy(_live)

    # Called from sync context without a running task — return snapshot directly.
    return copy.deepcopy(_live)


async def get_live_registration_index_async() -> dict[str, Any]:
    async with _lock:
        return copy.deepcopy(_live)


def apply_live_registration_index(miner: dict[str, Any], hotkey_lower: str) -> None:
    """Attach the latest scraped '#' to a miner row if known."""
    idx = _live.get("by_hotkey", {}).get(hotkey_lower)
    if idx is not None:
        miner["registration_index"] = idx
        total = _live.get("total")
        if total:
            miner["registration_index_total"] = total
    uid = _live.get("uid_by_hotkey", {}).get(hotkey_lower)
    if uid is not None and miner.get("uid") is None:
        miner["uid"] = uid


async def registration_index_refresh_loop() -> None:
    while True:
        try:
            await refresh_registration_index_live()
        except Exception as exc:
            async with _lock:
                _live["error"] = str(exc)
        await asyncio.sleep(REGISTRATION_INDEX_POLL_SECONDS)
