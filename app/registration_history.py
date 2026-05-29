"""Hotkey registration / deregistration timestamps for SN15."""

from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from app.taostats_client import TAOSTATS_API
from app.taomarketcap_client import fetch_sn15_active_neurons

NETUID = 15
TMC_EXTRINSICS_URL = "https://api.taomarketcap.com/internal/v1/extrinsics/"
CACHE_FILE = Path(__file__).resolve().parent.parent / ".cache" / "hotkey_registration_times.json"
REG_INDEX_FILE = Path(__file__).resolve().parent.parent / ".cache" / "sn15_register_limit_index.json"
CACHE_TTL_SEC = 300
REG_INDEX_TTL_SEC = 600
IMMUNITY_BLOCKS = 5000
BLOCK_SEC = 12
USER_AGENT = "SN15-ORO-Dashboard/1.0 (registration-history)"

_reg_index_lock = asyncio.Lock()


async def _taostats_latest(
    client: httpx.AsyncClient,
    path: str,
    hotkey: str,
    *,
    api_key: str,
) -> str | None:
    url = f"{TAOSTATS_API}{path}"
    params = {
        "netuid": NETUID,
        "hotkey": hotkey,
        "limit": 1,
        "order": "timestamp_desc",
    }
    headers = {
        "Authorization": api_key,
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    response = await client.get(url, params=params, headers=headers)
    if response.status_code != 200:
        return None
    rows = response.json().get("data") or []
    if not rows:
        return None
    return rows[0].get("timestamp")


async def _fetch_tmc_active_neurons() -> dict[str, dict[str, Any]]:
    return await fetch_sn15_active_neurons()


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    text = str(ts).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _iso_z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_reg_index_cache() -> dict[str, Any]:
    if not REG_INDEX_FILE.exists():
        return {}
    try:
        return json.loads(REG_INDEX_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_reg_index_cache(data: dict[str, Any]) -> None:
    REG_INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    REG_INDEX_FILE.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")


async def _fetch_register_limit_index() -> dict[str, dict[str, Any]]:
    """
    Build hotkey -> {registered_at, registration_block} from all SN15 register_limit extrinsics.
    ~700 events; cached on disk for 10 minutes.
    """
    now = datetime.now(timezone.utc).timestamp()
    cached = _load_reg_index_cache()
    if cached and now - cached.get("_ts", 0) < REG_INDEX_TTL_SEC:
        return cached.get("by_hotkey") or {}

    async with _reg_index_lock:
        cached = _load_reg_index_cache()
        if cached and now - cached.get("_ts", 0) < REG_INDEX_TTL_SEC:
            return cached.get("by_hotkey") or {}

        by_hotkey: dict[str, dict[str, Any]] = {}
        events: list[dict[str, Any]] = []
        offset = 0
        limit = 100

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(90.0, connect=10.0),
            follow_redirects=True,
        ) as client:
            total = None
            while total is None or offset < total:
                response = await client.get(
                    TMC_EXTRINSICS_URL,
                    params={
                        "subnet": NETUID,
                        "call_function": "register_limit",
                        "limit": limit,
                        "offset": offset,
                        "success": True,
                    },
                    headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                )
                response.raise_for_status()
                payload = response.json()
                if total is None:
                    total = int(payload.get("count") or 0)
                rows = payload.get("results") or []
                if not rows:
                    break
                for row in rows:
                    ts = row.get("timestamp")
                    block = row.get("block_number")
                    for call in row.get("calls") or []:
                        if call.get("function") != "register_limit":
                            continue
                        args = call.get("args") or {}
                        if args.get("netuid") != NETUID:
                            continue
                        hk = args.get("hotkey")
                        if not hk:
                            continue
                        key = str(hk).lower()
                        events.append(
                            {
                                "hotkey": key,
                                "timestamp": ts,
                                "block_number": block,
                            }
                        )
                        prev = by_hotkey.get(key)
                        if not prev or (ts and ts > prev.get("registered_at", "")):
                            by_hotkey[key] = {
                                "registered_at": ts,
                                "registration_block": block,
                            }
                offset += limit

        events.sort(key=lambda e: e.get("timestamp") or "")
        _save_reg_index_cache(
            {
                "_ts": now,
                "by_hotkey": by_hotkey,
                "events": events,
            }
        )
        return by_hotkey


def _infer_deregistered_at(
    hotkey: str,
    registered_at: str | None,
    registration_block: int | None,
    events: list[dict[str, Any]],
) -> str | None:
    """
    Estimate deregistration time when taostats is unavailable.
    Uses immunity period then the first register_limit by another hotkey after immunity ends.
    """
    reg_dt = _parse_iso(registered_at)
    if reg_dt is None:
        return None

    immunity_end = reg_dt + timedelta(seconds=IMMUNITY_BLOCKS * BLOCK_SEC)

    immunity_end_iso = _iso_z(immunity_end)
    hk_l = hotkey.lower()
    stint_start = registered_at or ""

    for event in events:
        ts = event.get("timestamp")
        if not ts or ts <= stint_start:
            continue
        if event.get("hotkey") == hk_l:
            stint_start = ts
            reg_dt = _parse_iso(ts) or reg_dt
            immunity_end = reg_dt + timedelta(seconds=IMMUNITY_BLOCKS * BLOCK_SEC)
            immunity_end_iso = _iso_z(immunity_end)
            continue
        if ts <= immunity_end_iso:
            continue
        return ts

    return None


async def _fetch_via_taostats(hotkeys: list[str], api_key: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    sem = asyncio.Semaphore(8)

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(25.0, connect=8.0),
        follow_redirects=True,
    ) as client:

        async def one(hk: str) -> None:
            key = hk.lower()
            async with sem:
                reg, dereg = await asyncio.gather(
                    _taostats_latest(
                        client,
                        "/api/subnet/neuron/registration/v1",
                        hk,
                        api_key=api_key,
                    ),
                    _taostats_latest(
                        client,
                        "/api/subnet/neuron/deregistration/v1",
                        hk,
                        api_key=api_key,
                    ),
                )
            out[key] = {
                "registered_at": reg,
                "deregistered_at": dereg,
            }

        await asyncio.gather(*(one(hk) for hk in hotkeys if hk.strip()))
    return out


def _load_cache() -> dict[str, Any]:
    if not CACHE_FILE.exists():
        return {}
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_cache(data: dict[str, Any]) -> None:
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")


def _cache_has_times(entry: dict[str, Any] | None) -> bool:
    if not entry:
        return False
    return bool(entry.get("registered_at") or entry.get("deregistered_at"))


async def fetch_hotkey_registration_times(
    hotkeys: list[str],
    *,
    subnet_registered: dict[str, bool | None] | None = None,
) -> dict[str, dict[str, Any]]:
    """
    Return per-hotkey {registered_at, deregistered_at} ISO timestamps.
    Sources: taostats API (if key set), TaoMarketCap register_limit index, active neurons.
    """
    keys = [h.strip() for h in hotkeys if h and h.strip()]
    if not keys:
        return {}

    now = datetime.now(timezone.utc).timestamp()
    cache = _load_cache()
    out: dict[str, dict[str, Any]] = {}
    missing: list[str] = []

    for hk in keys:
        key = hk.lower()
        cached = cache.get(key)
        if (
            cached
            and now - cached.get("_ts", 0) < CACHE_TTL_SEC
            and _cache_has_times(cached)
        ):
            out[key] = {k: v for k, v in cached.items() if not k.startswith("_")}
        else:
            missing.append(hk)

    if not missing:
        return out

    api_key = (os.environ.get("TAOSTATS_API_KEY") or "").strip()
    fresh: dict[str, dict[str, Any]] = {}

    if api_key:
        try:
            fresh = await _fetch_via_taostats(missing, api_key)
        except Exception:
            fresh = {}

    try:
        active = await _fetch_tmc_active_neurons()
    except Exception:
        active = {}

    reg_index = await _fetch_register_limit_index()
    reg_index_cache = _load_reg_index_cache()
    reg_events = reg_index_cache.get("events") or []

    for hk in missing:
        key = hk.lower()
        entry = dict(fresh.get(key) or {})

        active_row = active.get(key)
        if active_row:
            if not entry.get("registered_at"):
                entry["registered_at"] = active_row.get("registered_at")
            if entry.get("uid") is None and active_row.get("uid") is not None:
                entry["uid"] = active_row.get("uid")

        indexed = reg_index.get(key)
        if indexed:
            if not entry.get("registered_at"):
                entry["registered_at"] = indexed.get("registered_at")
            if entry.get("registration_block") is None:
                entry["registration_block"] = indexed.get("registration_block")

        is_registered = None
        if subnet_registered is not None:
            is_registered = subnet_registered.get(key)
        if is_registered is False and not entry.get("deregistered_at"):
            inferred = _infer_deregistered_at(
                hk,
                entry.get("registered_at"),
                entry.get("registration_block"),
                reg_events,
            )
            if inferred:
                entry["deregistered_at"] = inferred

        fresh[key] = entry

    for key, entry in fresh.items():
        if _cache_has_times(entry):
            cache[key] = {**entry, "_ts": now}
        out[key] = entry
    _save_cache(cache)

    return out
