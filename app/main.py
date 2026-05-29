"""SN15 ORO live dashboard — Python + FastAPI."""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app.cache_store import (
    leaderboard_cache,
    load_disk_race_detail,
    load_disk_races,
    save_disk_race_detail,
    save_disk_races,
)
from app.chain_lookup import get_chain_info
from app.hotkey_registry import hotkeys_dir, load_hotkey_registry, lookup_hotkey_name
from app.metrics_history import get_history, record_alpha, record_reg_cost, record_tao_usd
from app.registration_history import fetch_hotkey_registration_times
from app.tmc_registration_live import (
    get_live_registration_index_async,
    refresh_registration_index_live,
    registration_index_refresh_loop,
)
from app.taomarketcap_client import (
    fetch_sn15_registration_cost,
    fetch_sn15_tmc_registration_data,
    load_disk_registration_cost,
    set_http_client as set_tmc_http_client,
)
from app.taostats_account_client import (
    default_account_address,
    fetch_taostats_account_summary,
)
from app.taostats_metagraph_client import fetch_sn15_metagraph_emissions
from app.taostats_client import (
    fetch_sn15_taostats_metrics,
    fetch_taostats_nav_alpha_tao,
)
from app.cooldown_store import record_cooldown_from_error
from app.oro_client import (
    aggregate_miners,
    attach_miner_submit_times,
    enrich_agent_entries,
    fetch_agent_source_code,
    fetch_agent_evaluation_for_race,
    fetch_agents_evaluation_for_race,
    fetch_running_evaluations,
    fetch_agent_version_full,
    fetch_dashboard,
    fetch_full_leaderboard,
    fetch_race_detail,
    fetch_race_list,
    index_by_hotkey,
    set_http_client,
)

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

_dashboard_cache: dict | None = None
_dashboard_cache_at: datetime | None = None
_races_cache: list | None = None
_races_cache_at: datetime | None = None
_race_detail_cache: dict[str, tuple[dict, datetime]] = {}
_eval_cache: dict[str, tuple[dict, datetime]] = {}
_taostats_cache: tuple[dict, datetime] | None = None
_taostats_lock = asyncio.Lock()
_reg_cost_cache: tuple[dict, datetime] | None = None
_reg_cost_lock = asyncio.Lock()
_nav_live_cache: tuple[dict, datetime] | None = None
_nav_live_lock = asyncio.Lock()
_account_cache: tuple[dict, datetime] | None = None
_account_lock = asyncio.Lock()
_metagraph_cache: tuple[dict, datetime] | None = None
_metagraph_lock = asyncio.Lock()
_submit_times_cache: dict[str, tuple[dict[str, Any], datetime]] = {}
_races_lock = asyncio.Lock()
_race_detail_lock = asyncio.Lock()

_STALE_HTTP_STATUS = frozenset({403, 429, 503})

LIVE_POLL_SECONDS = 2
LEADERBOARD_REFRESH_SECONDS = 90
DASHBOARD_CACHE_SECONDS = LIVE_POLL_SECONDS
RACES_CACHE_SECONDS = 10
RACE_DETAIL_CACHE_SECONDS = LIVE_POLL_SECONDS
EVAL_CACHE_SECONDS = LIVE_POLL_SECONDS
EVAL_LIVE_CACHE_SECONDS = LIVE_POLL_SECONDS
MAX_EVAL_BATCH = 25
TAOSTATS_CACHE_SECONDS = LIVE_POLL_SECONDS
REG_COST_CACHE_SECONDS = LIVE_POLL_SECONDS
REG_COST_REFRESH_SECONDS = LIVE_POLL_SECONDS
NAV_LIVE_CACHE_SECONDS = 5
SUBMIT_TIMES_CACHE_SECONDS = 60
_leaderboard_bg_last_at: float = 0.0
RUNNING_EVAL_CACHE_SECONDS = LIVE_POLL_SECONDS
_running_eval_cache: tuple[list[dict[str, Any]], datetime] | None = None
_dashboard_refreshing = False
_races_refreshing = False
_qual_rank_cache: tuple[
    dict[str, dict[str, Any]], int | None, dict[str, list[dict[str, Any]]], datetime | None
] = ({}, None, {}, None)
_qual_rank_lock = asyncio.Lock()
ACCOUNT_CACHE_SECONDS = 60
METAGRAPH_CACHE_SECONDS = 120
QUAL_RANK_CACHE_SECONDS = 30


def _tao_usd_from_nav() -> float | None:
    if not _nav_live_cache:
        return None
    val = _nav_live_cache[0].get("tao_price_usd")
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _fresh(ts: datetime | None, seconds: int) -> bool:
    if ts is None:
        return False
    return (datetime.now(timezone.utc) - ts).total_seconds() < seconds


async def _refresh_leaderboard() -> dict[str, Any]:
    board = await fetch_full_leaderboard()
    board["miners"] = aggregate_miners(board["entries"])
    board["by_hotkey"] = index_by_hotkey(board["entries"])
    return leaderboard_cache.set(board)


async def _background_refresh_leaderboard(*, force: bool = False) -> None:
    global _leaderboard_bg_last_at

    now = time.time()
    if not force and now - _leaderboard_bg_last_at < LEADERBOARD_REFRESH_SECONDS:
        return
    if not leaderboard_cache.mark_refresh_start():
        return
    try:
        await _refresh_leaderboard()
        _leaderboard_bg_last_at = time.time()
    except Exception:
        pass
    finally:
        leaderboard_cache.mark_refresh_end()


async def _get_cached_leaderboard(*, wait: bool = False) -> dict[str, Any]:
    """Return cached leaderboard; refresh in background when stale."""
    mem = leaderboard_cache.get_memory()
    if mem:
        return mem

    stale = leaderboard_cache.get_sync(allow_stale=True)
    if stale and not wait:
        asyncio.create_task(_background_refresh_leaderboard())
        stale.setdefault("by_hotkey", index_by_hotkey(stale.get("entries", [])))
        if "miners" not in stale:
            stale["miners"] = aggregate_miners(stale.get("entries", []))
        return stale

    if stale and wait:
        asyncio.create_task(_background_refresh_leaderboard())
        stale.setdefault("by_hotkey", index_by_hotkey(stale.get("entries", [])))
        if "miners" not in stale:
            stale["miners"] = aggregate_miners(stale.get("entries", []))
        return stale

    return await _refresh_leaderboard()


async def _refresh_dashboard_cache(limit: int) -> None:
    global _dashboard_cache, _dashboard_cache_at, _dashboard_refreshing
    if _dashboard_refreshing:
        return
    _dashboard_refreshing = True
    try:
        data = await fetch_dashboard(limit)
        payload = {
            **data,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "_limit": limit,
        }
        _dashboard_cache = payload
        _dashboard_cache_at = datetime.now(timezone.utc)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429 and _dashboard_cache:
            return
        raise
    except Exception:
        pass
    finally:
        _dashboard_refreshing = False


async def _get_cached_dashboard(limit: int) -> dict:
    global _dashboard_cache, _dashboard_cache_at
    if (
        _dashboard_cache
        and _dashboard_cache.get("_limit") == limit
        and _fresh(_dashboard_cache_at, DASHBOARD_CACHE_SECONDS)
    ):
        return _dashboard_cache

    if _dashboard_cache and _dashboard_cache.get("_limit") == limit:
        asyncio.create_task(_refresh_dashboard_cache(limit))
        return _dashboard_cache

    await _refresh_dashboard_cache(limit)
    if _dashboard_cache:
        return _dashboard_cache
    raise RuntimeError("Dashboard data unavailable")


def _stale_races() -> list | None:
    if _races_cache:
        return _races_cache
    disk = load_disk_races()
    if disk:
        return disk
    return _races_from_disk_details()


def _races_from_disk_details() -> list[dict[str, Any]] | None:
    """Build a minimal race list from cached race detail files."""
    from app.cache_store import RACE_DETAILS_DIR

    if not RACE_DETAILS_DIR.is_dir():
        return None
    by_number: dict[int, dict[str, Any]] = {}
    for path in RACE_DETAILS_DIR.glob("race_*.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        race = payload.get("race") or {}
        num = race.get("race_number")
        rid = race.get("race_id")
        if num is None or not rid:
            continue
        by_number[int(num)] = {
            "race_id": rid,
            "race_number": int(num),
            "status": race.get("status", "UNKNOWN"),
            "qualifying_threshold": race.get("qualifying_threshold"),
            "winner_agent_name": race.get("winner_agent_name"),
            "winner_score": race.get("winner_score"),
            "qualifier_count": race.get("qualifier_count"),
            "qualifying_closes_at": race.get("qualifying_closes_at"),
            "race_completed_at": race.get("race_completed_at"),
            "is_current": False,
        }
    if not by_number:
        return None
    races = sorted(by_number.values(), key=lambda r: r["race_number"], reverse=True)
    races[0]["is_current"] = True
    return races


def _stale_race_detail(race_id: str, race_number: int | None = None) -> dict | None:
    mem = _race_detail_cache.get(race_id)
    if mem:
        return mem[0]
    return load_disk_race_detail(race_id, race_number=race_number)


async def _refresh_races_cache() -> None:
    global _races_cache, _races_cache_at, _races_refreshing
    if _races_refreshing:
        return
    _races_refreshing = True
    try:
        async with _races_lock:
            fresh = await fetch_race_list()
            _races_cache = fresh
            _races_cache_at = datetime.now(timezone.utc)
            save_disk_races(fresh)
    except Exception:
        pass
    finally:
        _races_refreshing = False


async def _get_cached_races() -> list:
    global _races_cache, _races_cache_at
    if _races_cache and _fresh(_races_cache_at, RACES_CACHE_SECONDS):
        return _races_cache

    stale = _races_cache or _stale_races()
    if stale:
        asyncio.create_task(_refresh_races_cache())
        return stale

    async with _races_lock:
        if _races_cache and _fresh(_races_cache_at, RACES_CACHE_SECONDS):
            return _races_cache
        try:
            fresh = await fetch_race_list()
            _races_cache = fresh
            _races_cache_at = datetime.now(timezone.utc)
            save_disk_races(fresh)
            return _races_cache
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in _STALE_HTTP_STATUS and stale:
                _races_cache = stale
                return stale
            raise
        except Exception:
            if stale:
                _races_cache = stale
                return stale
            raise


async def _refresh_race_detail_cache(
    race_id: str, *, race_number: int | None = None
) -> None:
    try:
        detail = await fetch_race_detail(race_id)
        now = datetime.now(timezone.utc)
        async with _race_detail_lock:
            _race_detail_cache[race_id] = (detail, now)
        save_disk_race_detail(race_id, race_number, detail)
    except Exception:
        pass


async def _get_cached_race_detail(
    race_id: str, *, race_number: int | None = None
) -> dict:
    cached = _race_detail_cache.get(race_id)
    if cached and _fresh(cached[1], RACE_DETAIL_CACHE_SECONDS):
        return cached[0]

    stale = cached[0] if cached else _stale_race_detail(race_id, race_number)
    if stale:
        asyncio.create_task(_refresh_race_detail_cache(race_id, race_number=race_number))
        return stale

    async with _race_detail_lock:
        cached = _race_detail_cache.get(race_id)
        if cached and _fresh(cached[1], RACE_DETAIL_CACHE_SECONDS):
            return cached[0]

        stale = _stale_race_detail(race_id, race_number)
        try:
            detail = await fetch_race_detail(race_id)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in _STALE_HTTP_STATUS and stale:
                return stale
            raise
        except Exception:
            if stale:
                return stale
            raise

        now = datetime.now(timezone.utc)
        _race_detail_cache[race_id] = (detail, now)
        save_disk_race_detail(race_id, race_number, detail)
        return detail


def _qual_rank_index_from_race_detail(detail: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], int | None]:
    """Qual rank by qualifying_score; race rank by race_score (1 = best)."""
    race = detail.get("race") or {}
    qualifiers = [
        q for q in (detail.get("qualifiers") or []) if not q.get("is_discarded")
    ]
    total = race.get("qualifier_count")
    if total is None:
        total = len(qualifiers)
    race_number = race.get("race_number")

    by_qual = sorted(
        qualifiers,
        key=lambda q: (q.get("qualifying_score") is None, -(q.get("qualifying_score") or 0)),
    )
    by_race = sorted(
        qualifiers,
        key=lambda q: (q.get("race_score") is None, -(q.get("race_score") or 0)),
    )

    qual_ranks: dict[str, int] = {}
    for i, q in enumerate(by_qual):
        aid = q.get("agent_version_id")
        if aid:
            qual_ranks[aid] = i + 1

    race_ranks: dict[str, int] = {}
    for i, q in enumerate(by_race):
        aid = q.get("agent_version_id")
        if not aid:
            continue
        api_rank = q.get("race_rank")
        race_ranks[aid] = int(api_rank) if api_rank is not None else i + 1

    index: dict[str, dict[str, Any]] = {}
    for q in qualifiers:
        aid = q.get("agent_version_id")
        if not aid:
            continue
        index[aid] = {
            "qual_rank": qual_ranks.get(aid),
            "qual_rank_total": int(total),
            "race_rank": race_ranks.get(aid),
            "race_rank_total": int(total),
            "recent_race_number": race_number,
            "qualifying_score": q.get("qualifying_score"),
            "race_score": q.get("race_score"),
            "in_recent_race": True,
        }
    return index, race_number


def _qualifiers_by_hotkey(detail: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for q in detail.get("qualifiers") or []:
        if q.get("is_discarded"):
            continue
        hk = (q.get("miner_hotkey") or "").lower()
        if hk:
            out.setdefault(hk, []).append(q)
    return out


def _race_info_from_qualifier(
    q: dict[str, Any],
    *,
    race_number: int | None,
    total: int,
    qual_rank: int | None = None,
    race_rank: int | None = None,
) -> dict[str, Any]:
    return {
        "qual_rank": int(qual_rank if qual_rank is not None else 1),
        "qual_rank_total": int(total),
        "race_rank": int(race_rank) if race_rank is not None else None,
        "race_rank_total": int(total),
        "recent_race_number": race_number,
        "qualifying_score": q.get("qualifying_score"),
        "race_score": q.get("race_score"),
        "in_recent_race": True,
    }


async def _build_recent_race_qual_rank_index() -> tuple[
    dict[str, dict[str, Any]], int | None, dict[str, list[dict[str, Any]]]
]:
    try:
        races = await _get_cached_races()
    except Exception:
        races = _stale_races() or []
    if not races:
        return {}, None, {}

    recent = next((r for r in races if r.get("is_current")), races[0])
    race_id = recent.get("race_id")
    race_number = recent.get("race_number")
    if not race_id:
        return {}, None, {}

    try:
        detail = await _get_cached_race_detail(race_id, race_number=race_number)
    except Exception:
        detail = _stale_race_detail(race_id, race_number=race_number)
    if not detail or not isinstance(detail, dict):
        return {}, race_number, {}

    index, num = _qual_rank_index_from_race_detail(detail)
    return index, num or race_number, _qualifiers_by_hotkey(detail)


async def _get_recent_race_qual_rank_index() -> tuple[
    dict[str, dict[str, Any]], int | None, dict[str, list[dict[str, Any]]]
]:
    global _qual_rank_cache
    cached_index, cached_num, cached_by_hk, cached_at = _qual_rank_cache
    if _fresh(cached_at, QUAL_RANK_CACHE_SECONDS):
        return cached_index, cached_num, cached_by_hk

    async with _qual_rank_lock:
        cached_index, cached_num, cached_by_hk, cached_at = _qual_rank_cache
        if _fresh(cached_at, QUAL_RANK_CACHE_SECONDS):
            return cached_index, cached_num, cached_by_hk
        index, race_number, by_hotkey = await _build_recent_race_qual_rank_index()
        _qual_rank_cache = (index, race_number, by_hotkey, datetime.now(timezone.utc))
        return index, race_number, by_hotkey


def _merge_race_fields(agent: dict[str, Any], info: dict[str, Any]) -> None:
    for key in (
        "qual_rank",
        "qual_rank_total",
        "race_rank",
        "race_rank_total",
        "recent_race_number",
        "qualifying_score",
        "race_score",
        "in_recent_race",
    ):
        if info.get(key) is not None:
            agent[key] = info[key]


def _attach_recent_qual_ranks(
    miners: list[dict[str, Any]],
    qual_index: dict[str, dict[str, Any]],
    qual_by_hotkey: dict[str, list[dict[str, Any]]] | None = None,
) -> None:
    by_hotkey = qual_by_hotkey or {}
    for miner in miners:
        agents = miner.get("agents") or []
        matched = False
        for agent in agents:
            info = qual_index.get(agent.get("agent_version_id") or "")
            if not info:
                continue
            _merge_race_fields(agent, info)
            matched = True

        if matched:
            continue
        hk = (miner.get("miner_hotkey") or "").lower()
        entries = by_hotkey.get(hk, [])
        if not entries or not agents:
            continue
        sample = next(iter(qual_index.values()), None)
        race_number = sample.get("recent_race_number") if sample else None
        total_val = (
            int(sample["qual_rank_total"])
            if sample and sample.get("qual_rank_total") is not None
            else len(entries)
        )
        sorted_entries = sorted(
            entries, key=lambda q: -(q.get("qualifying_score") or 0)
        )
        best = sorted_entries[0]
        aid = best.get("agent_version_id") or ""
        qual_rank = next(
            (i + 1 for i, q in enumerate(sorted_entries) if q.get("agent_version_id") == aid),
            1,
        )
        race_best = max(entries, key=lambda q: q.get("race_score") or -1)
        race_aid = race_best.get("agent_version_id") or ""
        race_rank = qual_index.get(race_aid, {}).get("race_rank")
        target = next(
            (a for a in agents if a.get("agent_version_id") == aid),
            agents[0],
        )
        if aid in qual_index:
            _merge_race_fields(target, qual_index[aid])
        else:
            info = _race_info_from_qualifier(
                best,
                race_number=race_number,
                total=total_val,
                qual_rank=qual_rank,
                race_rank=race_rank,
            )
            _merge_race_fields(target, info)


async def _get_cached_race_by_number(race_number: int) -> dict:
    try:
        races = await _get_cached_races()
    except Exception:
        races = load_disk_races() or []

    match = next((r for r in races if r["race_number"] == race_number), None)
    if match:
        try:
            detail = await _get_cached_race_detail(
                match["race_id"], race_number=race_number
            )
            detail["list_meta"] = match
            return detail
        except Exception:
            stale = load_disk_race_detail(
                match["race_id"], race_number=race_number
            )
            if stale:
                stale["list_meta"] = match
                stale["stale"] = True
                return stale
            raise

    stale = load_disk_race_detail(race_number=race_number)
    if stale:
        stale["stale"] = True
        return stale
    raise ValueError(f"Race #{race_number} not found")


def _eval_cache_key(race_number: int, agent_version_id: str) -> str:
    return f"{race_number}:{agent_version_id}"


def _pending_eval_grid(agent_version_id: str, race_number: int, race_id: str | None) -> dict[str, Any]:
    pending_cells = [{"status": "pending"} for _ in range(10)]
    return {
        "agent_version_id": agent_version_id,
        "race_number": race_number,
        "race_id": race_id,
        "categories": [
            {
                "name": name,
                "passed": 0,
                "total": 10,
                "pct": 0,
                "cells": list(pending_cells),
            }
            for name in ("Product", "Shop", "Voucher")
        ],
        "pending": True,
    }


async def _refresh_running_eval_cache() -> None:
    global _running_eval_cache
    try:
        running = await fetch_running_evaluations()
        _running_eval_cache = (running, datetime.now(timezone.utc))
    except Exception:
        pass


async def _running_eval_index() -> dict[str, dict[str, Any]]:
    global _running_eval_cache
    now = datetime.now(timezone.utc)
    if _running_eval_cache and _fresh(_running_eval_cache[1], RUNNING_EVAL_CACHE_SECONDS):
        running = _running_eval_cache[0]
    else:
        running = await fetch_running_evaluations()
        _running_eval_cache = (running, now)
    return {r["agent_version_id"]: r for r in running if r.get("agent_version_id")}


def _apply_running_overlay(
    data: dict[str, Any],
    running: dict[str, dict[str, Any]],
    *,
    race_id: str | None,
) -> dict[str, Any]:
    aid = data.get("agent_version_id")
    row = running.get(aid)
    if not row:
        return data
    if race_id and row.get("race_id") and row.get("race_id") != race_id:
        return data
    raw = row.get("progress_percent")
    pct: float | None = None
    if raw is not None:
        try:
            pct = float(raw)
            if 0 < pct <= 1:
                pct *= 100.0
            pct = max(0.0, min(100.0, pct))
        except (TypeError, ValueError):
            pct = None
    data = {**data, "evaluating": True, "progress_percent": pct}
    return data


async def _get_cached_evaluations(
    agent_version_ids: list[str],
    race_number: int,
    *,
    race_id: str | None = None,
    live: bool = False,
) -> dict[str, dict[str, Any]]:
    ids = [aid for aid in agent_version_ids if aid][:MAX_EVAL_BATCH]
    out: dict[str, dict[str, Any]] = {}
    missing: list[str] = []
    now = datetime.now(timezone.utc)
    cache_ttl = EVAL_LIVE_CACHE_SECONDS if live else EVAL_CACHE_SECONDS
    running_index: dict[str, dict[str, Any]] = {}
    if live:
        try:
            running_index = await _running_eval_index()
        except Exception:
            running_index = {}

    for aid in ids:
        key = _eval_cache_key(race_number, aid)
        cached = _eval_cache.get(key)
        if cached and _fresh(cached[1], cache_ttl):
            out[aid] = _apply_running_overlay(cached[0], running_index, race_id=race_id)
        else:
            missing.append(aid)

    if missing:
        try:
            fresh = await fetch_agents_evaluation_for_race(
                missing, race_number, race_id=race_id
            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                for aid in missing:
                    key = _eval_cache_key(race_number, aid)
                    cached = _eval_cache.get(key)
                    if cached:
                        out[aid] = _apply_running_overlay(
                            cached[0], running_index, race_id=race_id
                        )
                    else:
                        out[aid] = _apply_running_overlay(
                            _pending_eval_grid(aid, race_number, race_id),
                            running_index,
                            race_id=race_id,
                        )
                return out
            raise
        for aid, data in fresh.items():
            merged = _apply_running_overlay(data, running_index, race_id=race_id)
            _eval_cache[_eval_cache_key(race_number, aid)] = (merged, now)
            out[aid] = merged

    return out


def _apply_reg_cost_to_nav(nav: dict[str, Any], reg: dict[str, Any]) -> dict[str, Any]:
    """Merge TaoMarketCap registration cost into navbar payload."""
    merged = {**nav}
    if reg.get("registration_cost_tao") is not None:
        merged["registration_cost_tao"] = reg["registration_cost_tao"]
    if reg.get("registration_cost"):
        merged["registration_cost"] = reg["registration_cost"]
    if reg.get("registration_page_url"):
        merged["registration_page_url"] = reg["registration_page_url"]
    merged["registration_source"] = reg.get("source", "taomarketcap")
    if reg.get("registration_cost_rao") is not None:
        merged["registration_cost_rao"] = reg["registration_cost_rao"]
    return merged


def _merged_nav_payload(*, reg_stale: bool = False) -> dict[str, Any] | None:
    if not _nav_live_cache:
        return None
    nav = {**_nav_live_cache[0]}
    if _reg_cost_cache:
        nav = _apply_reg_cost_to_nav(nav, _reg_cost_cache[0])
        if reg_stale:
            nav["registration_stale"] = True
    return nav


def _seed_reg_cost_from_disk() -> None:
    global _reg_cost_cache
    if _reg_cost_cache:
        return
    disk = load_disk_registration_cost()
    if disk:
        _reg_cost_cache = (disk, datetime.now(timezone.utc))


async def _refresh_reg_cost_cache(*, network: bool = True) -> None:
    global _reg_cost_cache
    if _reg_cost_cache is None:
        _seed_reg_cost_from_disk()
    try:
        data = await fetch_sn15_registration_cost(use_disk_cache=not network)
        data["fetched_at"] = datetime.now(timezone.utc).isoformat()
        if data.get("registration_cost_tao") is not None:
            await record_reg_cost(float(data["registration_cost_tao"]))
        _reg_cost_cache = (data, datetime.now(timezone.utc))
    except Exception:
        pass


async def _reg_cost_refresh_loop() -> None:
    """Refresh TaoMarketCap reg cost on its own schedule (navbar stays instant)."""
    _seed_reg_cost_from_disk()
    await asyncio.sleep(0.2)
    while True:
        await _refresh_reg_cost_cache(network=True)
        await asyncio.sleep(REG_COST_REFRESH_SECONDS)


async def _refresh_nav_live_cache() -> None:
    global _nav_live_cache
    try:
        data = await fetch_taostats_nav_alpha_tao()
        data["fetched_at"] = datetime.now(timezone.utc).isoformat()
        if data.get("tao_price_usd") is not None:
            await record_tao_usd(float(data["tao_price_usd"]))
        if data.get("alpha_price_tao") is not None:
            await record_alpha(float(data["alpha_price_tao"]))
        _nav_live_cache = (data, datetime.now(timezone.utc))
    except Exception:
        pass


async def _refresh_chain_neurons_blob() -> None:
    try:
        from app.chain_lookup import refresh_neurons_blob

        await refresh_neurons_blob()
    except Exception:
        pass


async def _warm_miner_cooldown_cache() -> None:
    """Pre-fetch ORO submit cooldown for local wallet hotkeys (background)."""
    await asyncio.sleep(1.0)
    try:
        reg = load_hotkey_registry()
        miners = [{"miner_hotkey": hk, "agents": []} for hk in reg]
        if miners:
            await attach_miner_submit_times(miners, force_refresh=True, fast=False)
    except Exception:
        pass


async def _live_refresh_loop() -> None:
    """Keep in-memory caches warm so API handlers return instantly."""
    await asyncio.sleep(0.5)
    tick = 0
    while True:
        tick += 1
        tasks = [
            _refresh_dashboard_cache(50),
            _refresh_nav_live_cache(),
        ]
        if tick % 5 == 0:
            tasks.append(_refresh_races_cache())
            tasks.append(_refresh_running_eval_cache())
        if tick % max(1, LEADERBOARD_REFRESH_SECONDS // LIVE_POLL_SECONDS) == 0:
            tasks.append(_background_refresh_leaderboard(force=True))
        if tick % 15 == 0:
            tasks.append(_refresh_chain_neurons_blob())
        await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.sleep(LIVE_POLL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = httpx.AsyncClient(
        timeout=httpx.Timeout(30.0, connect=10.0),
        limits=httpx.Limits(max_connections=32, max_keepalive_connections=24),
        headers={
            "Accept": "application/json",
            "User-Agent": "SN15-ORO-Dashboard/1.0",
        },
    )
    set_http_client(client)
    set_tmc_http_client(client)
    global _races_cache, _races_cache_at
    disk_races = load_disk_races() or _races_from_disk_details()
    if disk_races:
        _races_cache = disk_races
        _races_cache_at = datetime.now(timezone.utc)
    refresh_task = asyncio.create_task(_live_refresh_loop())
    reg_cost_task = asyncio.create_task(_reg_cost_refresh_loop())
    cooldown_warm_task = asyncio.create_task(_warm_miner_cooldown_cache())
    reg_index_task = asyncio.create_task(registration_index_refresh_loop())
    _seed_reg_cost_from_disk()
    try:
        await asyncio.gather(
            _background_refresh_leaderboard(force=True),
            _refresh_dashboard_cache(50),
            _refresh_races_cache(),
            _refresh_nav_live_cache(),
            _refresh_reg_cost_cache(network=True),
            refresh_registration_index_live(),
            return_exceptions=True,
        )
    except Exception:
        pass
    yield
    refresh_task.cancel()
    reg_cost_task.cancel()
    cooldown_warm_task.cancel()
    reg_index_task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await refresh_task
        await reg_cost_task
        await cooldown_warm_task
        await reg_index_task
    await client.aclose()


app = FastAPI(
    title="SN15 ORO Dashboard",
    description="Real-time Bittensor Subnet 15 data from api.oroagents.com",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.middleware("http")
async def _no_cache_static_assets(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/static/") and path.rsplit(".", 1)[-1] in {"css", "js"}:
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


def _static_version() -> str:
    static_dir = BASE_DIR / "static"
    if not static_dir.is_dir():
        return "1"
    mtimes = [p.stat().st_mtime for p in static_dir.rglob("*") if p.is_file()]
    return str(int(max(mtimes, default=0)))


def _page(request: Request, template: str):
    return templates.TemplateResponse(
        request,
        template,
        {"active_path": request.url.path, "static_version": _static_version()},
    )


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse(
        BASE_DIR / "static" / "favicon.svg",
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/", response_class=HTMLResponse)
async def page_index(request: Request):
    return _page(request, "index.html")


@app.get("/qualifying", response_class=HTMLResponse)
async def page_qualifying(request: Request):
    return _page(request, "qualifying.html")


@app.get("/race", response_class=HTMLResponse)
async def page_race(request: Request):
    return _page(request, "race.html")


@app.get("/my-miners", response_class=HTMLResponse)
async def page_my_miners(request: Request):
    return _page(request, "my_miners.html")


@app.get("/all-miners", response_class=HTMLResponse)
async def page_all_miners(request: Request):
    return _page(request, "all_miners.html")


@app.get("/api/dashboard")
async def api_dashboard(limit: int = Query(200, ge=10, le=500)):
    try:
        return await _get_cached_dashboard(limit)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/races")
async def api_races():
    try:
        return {"races": await _get_cached_races()}
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise HTTPException(
                status_code=503,
                detail="ORO API rate limit reached. Try again in a minute.",
            ) from exc
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/races/{race_id}")
async def api_race_detail(race_id: str):
    try:
        return await _get_cached_race_detail(race_id)
    except Exception as exc:
        stale = _stale_race_detail(race_id)
        if stale:
            stale["stale"] = True
            return stale
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/races/by-number/{race_number}")
async def api_race_by_number(race_number: int):
    try:
        return await _get_cached_race_by_number(race_number)
    except ValueError as exc:
        stale = load_disk_race_detail(race_number=race_number)
        if stale:
            stale["stale"] = True
            return stale
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        stale = load_disk_race_detail(race_number=race_number)
        if stale:
            stale["stale"] = True
            return stale
        if exc.response.status_code in _STALE_HTTP_STATUS:
            raise HTTPException(
                status_code=503,
                detail="ORO API is temporarily unavailable. Try again shortly.",
            ) from exc
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        stale = load_disk_race_detail(race_number=race_number)
        if stale:
            stale["stale"] = True
            return stale
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/miners")
async def api_all_miners(
    search: str = Query("", max_length=200),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    try:
        board = await _get_cached_leaderboard()
        miners = board["miners"]
        if search.strip():
            q = search.strip().lower()
            miners = [
                m
                for m in miners
                if q in m["miner_hotkey"].lower()
                or any(q in a.get("agent_name", "").lower() for a in m["agents"])
            ]
        total = len(miners)
        page = miners[offset : offset + limit]
        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "fetched_at": board["fetched_at"],
            "network_total_agents": board["total"],
            "miners": page,
            "cache_refreshing": leaderboard_cache.is_refreshing(),
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


class HotkeysBody(BaseModel):
    hotkeys: list[str]


class CooldownReportBody(BaseModel):
    hotkey: str
    remaining_seconds: int | None = None
    error_message: str | None = None
    error_json: dict[str, Any] | None = None


class EnrichBatchBody(BaseModel):
    agent_version_ids: list[str]
    include_code: bool = False


class EvaluationBatchBody(BaseModel):
    agent_version_ids: list[str]
    race_number: int
    race_id: str | None = None
    live: bool = False


def _unique_hotkeys_in_order(hotkeys: list[str]) -> list[str]:
    order: list[str] = []
    seen: set[str] = set()
    for raw in hotkeys:
        hk = raw.strip()
        if not hk:
            continue
        key = hk.lower()
        if key in seen:
            continue
        seen.add(key)
        order.append(hk)
    return order


async def _miners_for_hotkeys(
    hotkeys: list[str],
    *,
    enrich: bool = False,
    include_code: bool = False,
    include_registration: bool = False,
) -> dict[str, Any]:
    registered = _unique_hotkeys_in_order(hotkeys)
    if not registered:
        return {
            "miners": [],
            "registered_hotkeys": [],
            "entries": [],
            "suite": None,
            "total_on_network": 0,
        }

    board, chain_info, qual_rank_result = await asyncio.gather(
        _get_cached_leaderboard(),
        get_chain_info(registered, fetch_identity=True),
        _get_recent_race_qual_rank_index(),
    )
    live_reg = await get_live_registration_index_async()
    if live_reg.get("by_hotkey"):
        tmc_uids = live_reg.get("uid_by_hotkey") or {}
        tmc_reg_index = live_reg.get("by_hotkey") or {}
        tmc_reg_index_total = int(live_reg.get("total") or 0)
    else:
        tmc_uids, tmc_reg_index, tmc_reg_index_total, _tmc_neuron_total = (
            await fetch_sn15_tmc_registration_data(use_disk_cache=False)
        )
    qual_index, _recent_race_for_qual, qual_by_hotkey = qual_rank_result
    by_hotkey = board.get("by_hotkey") or index_by_hotkey(board["entries"])

    miners_out: list[dict[str, Any]] = []
    all_matched: list[dict[str, Any]] = []

    for hk in registered:
        entries = by_hotkey.get(hk.lower(), [])
        all_matched.extend(entries)
        if entries:
            miner = aggregate_miners(entries)[0]
            miner["on_leaderboard"] = True
        else:
            miner = {
                "miner_hotkey": hk,
                "agents": [],
                "agent_count": 0,
                "best_final_score": 0.0,
                "best_rank": None,
                "is_miner_banned": False,
                "has_active_qualifier": False,
                "has_current_top": False,
                "on_leaderboard": False,
            }
        if enrich and miner["agents"]:
            miner["agents"] = await enrich_agent_entries(
                miner["agents"], include_code=include_code
            )
        chain = chain_info.get(hk.lower(), {})
        tmc_uid = tmc_uids.get(hk.lower())
        chain_uid = chain.get("uid")
        miner["uid"] = tmc_uid if tmc_uid is not None else chain_uid
        miner["last_uid"] = chain.get("last_uid")
        miner["tmc_uid"] = tmc_uid
        reg_index = tmc_reg_index.get(hk.lower())
        if reg_index is not None:
            miner["registration_index"] = reg_index
            miner["registration_index_total"] = tmc_reg_index_total
        miner["chain_name"] = chain.get("chain_name")
        miner["coldkey"] = chain.get("coldkey")
        miner["subnet_registered"] = chain.get("subnet_registered")
        registry_name = lookup_hotkey_name(hk)
        if registry_name:
            miner["registry_name"] = registry_name
        miners_out.append(miner)

    await _attach_submit_times_cached(miners_out, fast=True)
    _attach_recent_qual_ranks(miners_out, qual_index, qual_by_hotkey)

    if include_registration:
        subnet_registered_map = {
            (m.get("miner_hotkey") or "").lower(): m.get("subnet_registered")
            for m in miners_out
        }
        try:
            reg_times = await fetch_hotkey_registration_times(
                registered,
                subnet_registered=subnet_registered_map,
            )
        except Exception:
            reg_times = {}
        for miner in miners_out:
            hk = (miner.get("miner_hotkey") or "").lower()
            times = reg_times.get(hk, {})
            if times.get("registered_at"):
                miner["hotkey_registered_at"] = times["registered_at"]
            if times.get("deregistered_at"):
                miner["deregistered_at"] = times["deregistered_at"]

    return {
        "suite": board["suite"],
        "total_on_network": board["total"],
        "registered_hotkeys": registered,
        "miners": miners_out,
        "entries": all_matched,
        "fetched_at": board["fetched_at"],
        "cache_refreshing": leaderboard_cache.is_refreshing(),
        "my_summary": {
            "qualified_count": sum(1 for m in miners_out if m.get("has_active_qualifier")),
            "hotkey_count": len(registered),
            "registered_count": sum(
                1 for m in miners_out if m.get("subnet_registered") is True
            ),
            "deregistered_count": sum(
                1 for m in miners_out if m.get("subnet_registered") is False
            ),
        },
    }


def _miner_cooldown_snapshot(miner: dict[str, Any]) -> dict[str, Any]:
    snap: dict[str, Any] = {"last_submit_at": miner.get("last_submit_at")}
    if "can_submit" in miner:
        snap["can_submit"] = miner["can_submit"]
    if miner.get("next_allowed_at"):
        snap["next_allowed_at"] = miner["next_allowed_at"]
    if miner.get("cooldown_source"):
        snap["cooldown_source"] = miner["cooldown_source"]
    return snap


def _apply_cached_cooldown(miner: dict[str, Any], cached: dict[str, Any]) -> None:
    miner["last_submit_at"] = cached.get("last_submit_at")
    if "can_submit" in cached:
        miner["can_submit"] = cached["can_submit"]
    if cached.get("next_allowed_at"):
        miner["next_allowed_at"] = cached["next_allowed_at"]
    else:
        miner.pop("next_allowed_at", None)
    if cached.get("cooldown_source"):
        miner["cooldown_source"] = cached["cooldown_source"]
    else:
        miner.pop("cooldown_source", None)


async def _attach_submit_times_cached(
    miners: list[dict[str, Any]], *, force: bool = False, fast: bool = False
) -> None:
    """Attach submit times; skip network when per-hotkey cache is fresh."""
    global _submit_times_cache
    now = datetime.now(timezone.utc)
    need_fetch: list[dict[str, Any]] = []

    for miner in miners:
        hk = (miner.get("miner_hotkey") or "").lower()
        if not force and hk:
            cached = _submit_times_cache.get(hk)
            if cached and _fresh(cached[1], SUBMIT_TIMES_CACHE_SECONDS):
                _apply_cached_cooldown(miner, cached[0])
                continue
        need_fetch.append(miner)

    if need_fetch:
        await attach_miner_submit_times(
            need_fetch, force_refresh=force and not fast, fast=fast
        )
        for miner in need_fetch:
            hk = (miner.get("miner_hotkey") or "").lower()
            if hk:
                _submit_times_cache[hk] = (_miner_cooldown_snapshot(miner), now)


@app.post("/api/my-miners/submit-times")
async def api_my_miners_submit_times(body: HotkeysBody):
    """Lightweight refresh of submit times + cooldown (no full enrich)."""
    try:
        board = await _get_cached_leaderboard()
        by_hotkey = board.get("by_hotkey") or index_by_hotkey(board["entries"])
        miners = []
        for hk in _unique_hotkeys_in_order(body.hotkeys):
            entries = by_hotkey.get(hk.lower(), [])
            if entries:
                stub = aggregate_miners(entries)[0]
                miners.append(
                    {
                        "miner_hotkey": hk,
                        "agents": stub.get("agents") or [],
                    }
                )
            else:
                miners.append({"miner_hotkey": hk, "agents": []})
        await attach_miner_submit_times(miners, force_refresh=False, fast=False)
        now = datetime.now(timezone.utc)
        for miner in miners:
            hk = (miner.get("miner_hotkey") or "").lower()
            if hk:
                _submit_times_cache[hk] = (_miner_cooldown_snapshot(miner), now)
        return {
            "miners": [
                {
                    "miner_hotkey": m["miner_hotkey"],
                    "last_submit_at": m.get("last_submit_at"),
                    "can_submit": m.get("can_submit"),
                    "next_allowed_at": m.get("next_allowed_at"),
                    "cooldown_source": m.get("cooldown_source"),
                }
                for m in miners
            ],
            "fetched_at": now.isoformat(),
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/my-miners/report-cooldown")
async def api_my_miners_report_cooldown(body: CooldownReportBody):
    """Record exact ORO cooldown from a failed `oro submit` (CLI/API error)."""
    hotkey = body.hotkey.strip()
    if not hotkey:
        raise HTTPException(status_code=400, detail="hotkey is required")
    try:
        rec = record_cooldown_from_error(
            hotkey,
            remaining_seconds=body.remaining_seconds,
            error_message=body.error_message,
            error_json=body.error_json,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    hk = hotkey.lower()
    snap = {
        "can_submit": rec.get("can_submit"),
        "next_allowed_at": rec.get("next_allowed_at"),
        "cooldown_source": rec.get("source"),
    }
    _submit_times_cache[hk] = (snap, datetime.now(timezone.utc))
    return {
        "ok": True,
        "miner_hotkey": hotkey,
        "can_submit": rec.get("can_submit"),
        "next_allowed_at": rec.get("next_allowed_at"),
        "cooldown_source": rec.get("source"),
    }


@app.post("/api/my-miners/registration-times")
async def api_my_miners_registration_times(body: HotkeysBody):
    """Registration/deregistration timestamps (loaded after the main table)."""
    registered = _unique_hotkeys_in_order(body.hotkeys)
    if not registered:
        return {"miners": [], "fetched_at": datetime.now(timezone.utc).isoformat()}
    try:
        chain_info = await get_chain_info(registered)
        subnet_registered_map = {
            hk.lower(): chain_info.get(hk.lower(), {}).get("subnet_registered")
            for hk in registered
        }
        reg_times = await fetch_hotkey_registration_times(
            registered,
            subnet_registered=subnet_registered_map,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    miners_out = []
    for hk in registered:
        key = hk.lower()
        times = reg_times.get(key, {})
        chain = chain_info.get(key, {})
        row: dict[str, Any] = {"miner_hotkey": hk}
        if times.get("registered_at"):
            row["hotkey_registered_at"] = times["registered_at"]
        if times.get("deregistered_at"):
            row["deregistered_at"] = times["deregistered_at"]
        uid = times.get("uid")
        if uid is None:
            uid = chain.get("uid")
        if uid is not None:
            row["uid"] = uid
        if chain.get("last_uid") is not None:
            row["last_uid"] = chain.get("last_uid")
        miners_out.append(row)
    return {
        "miners": miners_out,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/my-miners")
async def api_my_miners(
    body: HotkeysBody,
    enrich: bool = Query(False, description="Fetch live status per agent (slower)"),
    include_code: bool = Query(False, description="Include download URLs (slowest)"),
):
    try:
        return await _miners_for_hotkeys(
            body.hotkeys, enrich=enrich, include_code=include_code
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/my-miners")
async def api_my_miners_get(
    hotkeys: str = Query("", description="Comma-separated SS58 hotkeys"),
    enrich: bool = Query(False),
    include_code: bool = Query(False),
):
    keys = [h.strip() for h in hotkeys.split(",") if h.strip()]
    try:
        return await _miners_for_hotkeys(keys, enrich=enrich, include_code=include_code)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/agents/enrich")
async def api_enrich_agents(body: EnrichBatchBody):
    """Enrich agent rows after fast table load (status + optional code links)."""
    try:
        board = await _get_cached_leaderboard()
        id_set = {aid.strip() for aid in body.agent_version_ids if aid.strip()}
        entries = [e for e in board["entries"] if e["agent_version_id"] in id_set]
        enriched = await enrich_agent_entries(
            entries, include_code=body.include_code
        )
        by_id = {e["agent_version_id"]: e for e in enriched}
        return {"agents": by_id}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/miners/{hotkey}/agents")
async def api_miner_agents(hotkey: str, enrich: bool = Query(False)):
    try:
        data = await _miners_for_hotkeys([hotkey], enrich=enrich)
        if not data["miners"]:
            raise HTTPException(status_code=404, detail="Miner not found on leaderboard")
        return data
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/agent-versions/{agent_version_id}")
async def api_agent_version(agent_version_id: str):
    try:
        return await fetch_agent_version_full(agent_version_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/agent-versions/{agent_version_id}/evaluation")
async def api_agent_evaluation(
    agent_version_id: str,
    race_number: int = Query(..., description="Race number to show evaluation for"),
    race_id: str | None = Query(None, description="Race UUID for the evaluation grid"),
):
    try:
        return await fetch_agent_evaluation_for_race(
            agent_version_id, race_number, race_id=race_id
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/agent-versions/{agent_version_id}/source")
async def api_agent_source(agent_version_id: str):
    try:
        return await fetch_agent_source_code(agent_version_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/evaluations/running")
async def api_running_evaluations():
    """Live evaluation progress for race page progress bars."""
    try:
        running = await _running_eval_index()
        return {
            "running": list(running.values()),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/agents/evaluation")
async def api_agents_evaluation(body: EvaluationBatchBody):
    try:
        evaluations = await _get_cached_evaluations(
            body.agent_version_ids,
            body.race_number,
            race_id=body.race_id,
            live=body.live,
        )
        return {
            "evaluations": evaluations,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "live": body.live,
        }
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise HTTPException(
                status_code=503,
                detail="ORO API rate limit reached. Evaluation grids may be incomplete.",
            ) from exc
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/hotkey-registry")
async def api_hotkey_registry():
    """Display names from local wallet directory (SN15_HOTKEYS_DIR)."""
    try:
        names = load_hotkey_registry()
        return {"names": names, "directory": str(hotkeys_dir())}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/taostats/account")
async def api_taostats_account(address: str | None = Query(None)):
    """TaoStats coldkey balance cards (Balance, Breakdown, 24h change)."""
    global _account_cache
    addr = (address or default_account_address()).strip()
    now = datetime.now(timezone.utc)
    async with _account_lock:
        if (
            _account_cache
            and _account_cache[0].get("address") == addr
            and _fresh(_account_cache[1], ACCOUNT_CACHE_SECONDS)
        ):
            return {**_account_cache[0], "cached": True}
        try:
            tao_usd = _tao_usd_from_nav()
            data = await fetch_taostats_account_summary(addr, tao_usd=tao_usd)
            data["fetched_at"] = now.isoformat()
            data["cached"] = False
            _account_cache = (data, now)
            return data
        except Exception as exc:
            if _account_cache and _account_cache[0].get("address") == addr:
                stale = {**_account_cache[0], "cached": True, "stale": True, "error": str(exc)}
                return stale
            raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/taostats/metagraph")
async def api_taostats_metagraph():
    """SN15 metagraph alpha emission per hotkey (TaoStats scrape)."""
    global _metagraph_cache
    now = datetime.now(timezone.utc)
    async with _metagraph_lock:
        if _metagraph_cache and _fresh(_metagraph_cache[1], METAGRAPH_CACHE_SECONDS):
            return {**_metagraph_cache[0], "cached": True}
        try:
            data = await fetch_sn15_metagraph_emissions()
            data["fetched_at"] = now.isoformat()
            data["cached"] = False
            _metagraph_cache = (data, now)
            return data
        except Exception as exc:
            if _metagraph_cache:
                stale = {**_metagraph_cache[0], "cached": True, "stale": True, "error": str(exc)}
                return stale
            raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/taostats/sn15")
async def api_taostats_sn15():
    """Alpha price (taostats) and registration cost (TaoMarketCap) for SN15."""
    global _taostats_cache
    now = datetime.now(timezone.utc)
    async with _taostats_lock:
        if _taostats_cache and _fresh(_taostats_cache[1], TAOSTATS_CACHE_SECONDS):
            payload = {**_taostats_cache[0], "cached": True}
            return payload
        try:
            data = await fetch_sn15_taostats_metrics()
            data["fetched_at"] = now.isoformat()
            data["cached"] = False
            if data.get("alpha_price_tao") is not None:
                await record_alpha(float(data["alpha_price_tao"]))
            _taostats_cache = (data, now)
            return data
        except Exception as exc:
            if _taostats_cache:
                stale = {**_taostats_cache[0], "cached": True, "stale": True}
                stale["error"] = str(exc)
                return stale
            raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/tmc/registration-index")
async def api_tmc_registration_index():
    """Live TaoMarketCap 'To be Removed' table '#' (refreshed every 2s on the server)."""
    data = await get_live_registration_index_async()
    if not data.get("by_hotkey"):
        try:
            data = await refresh_registration_index_live()
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "by_hotkey": data.get("by_hotkey") or {},
        "by_uid": data.get("by_uid") or {},
        "total": data.get("total") or 0,
        "fetched_at": data.get("fetched_at"),
        "error": data.get("error"),
        "source": "taomarketcap",
        "poll_seconds": 2,
    }


@app.get("/api/registration-cost/sn15")
async def api_registration_cost_sn15():
    """SN15 registration cost from TaoMarketCap (memory cache, background refresh)."""
    _seed_reg_cost_from_disk()
    async with _reg_cost_lock:
        fresh = _reg_cost_cache and _fresh(_reg_cost_cache[1], REG_COST_CACHE_SECONDS)
        if _reg_cost_cache and fresh:
            return {**_reg_cost_cache[0], "cached": True}
        if _reg_cost_cache:
            asyncio.create_task(_refresh_reg_cost_cache(network=True))
            return {**_reg_cost_cache[0], "cached": True, "stale": True}
    await _refresh_reg_cost_cache(network=True)
    async with _reg_cost_lock:
        if _reg_cost_cache:
            return {**_reg_cost_cache[0], "cached": False}
    raise HTTPException(status_code=502, detail="Registration cost unavailable")


@app.get("/api/nav-metrics/live")
async def api_nav_metrics_live():
    """TAO/USD + alpha (taostats) and reg cost (TaoMarketCap, cached)."""
    global _nav_live_cache
    _seed_reg_cost_from_disk()
    async with _nav_live_lock:
        nav_fresh = _nav_live_cache and _fresh(_nav_live_cache[1], NAV_LIVE_CACHE_SECONDS)
        reg_fresh = _reg_cost_cache and _fresh(_reg_cost_cache[1], REG_COST_CACHE_SECONDS)
        merged = _merged_nav_payload(reg_stale=bool(_reg_cost_cache and not reg_fresh))
        if merged and nav_fresh and reg_fresh:
            return {**merged, "cached": True}
        if merged:
            if not nav_fresh:
                asyncio.create_task(_refresh_nav_live_cache())
            if not reg_fresh:
                asyncio.create_task(_refresh_reg_cost_cache())
            return {**merged, "cached": True, "stale": not (nav_fresh and reg_fresh)}
    await asyncio.gather(
        _refresh_nav_live_cache(),
        _refresh_reg_cost_cache(),
        return_exceptions=True,
    )
    async with _nav_live_lock:
        merged = _merged_nav_payload()
        if merged:
            return {**merged, "cached": False}
    raise HTTPException(status_code=502, detail="Nav metrics unavailable")


@app.get("/api/metrics/history/{metric}")
async def api_metrics_history(
    metric: str,
    hours: float = Query(6, ge=0.25, le=48),
):
    """tao_usd, alpha, or reg_cost time series collected by this dashboard."""
    if metric not in ("alpha", "reg_cost", "tao_usd"):
        raise HTTPException(
            status_code=400,
            detail="metric must be tao_usd, alpha, or reg_cost",
        )
    return await get_history(metric, hours=hours)


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "source": "https://api.oroagents.com",
        "leaderboard_cached": leaderboard_cache.get_memory() is not None,
        "leaderboard_refreshing": leaderboard_cache.is_refreshing(),
    }


@app.post("/api/cache/refresh")
async def api_refresh_cache():
    """Force refresh leaderboard cache."""
    try:
        board = await _refresh_leaderboard()
        return {"ok": True, "fetched_at": board["fetched_at"], "total": board["total"]}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
