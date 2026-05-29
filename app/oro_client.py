"""Fetch live ORO subnet data from the official public API."""

from __future__ import annotations

import asyncio
import io
import json
import time
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from app.cooldown_store import (
    apply_cooldown_record,
    get_cooldown_record,
    persist_cooldown_record,
)
from app.oro_miner_auth import (
    build_auth_headers,
    load_keypair,
    parse_miner_agents_response,
)

_RETRYABLE_STATUS = frozenset({403, 429, 503})
_MAX_RETRIES = 4

ORO_API = "https://api.oroagents.com"
ORO_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "SN15-ORO-Dashboard/1.0",
}
DEFAULT_LEADERBOARD_LIMIT = 200
LEADERBOARD_PAGE_SIZE = 500
PARALLEL_PAGE_LIMIT = 8

_shared_client: httpx.AsyncClient | None = None
_SUBMIT_STATUS_CACHE: dict[str, tuple[str | None, float]] = {}
_SUBMIT_STATUS_TTL = 120.0
_MINER_COOLDOWN_CACHE: dict[str, tuple[dict[str, Any], float]] = {}
_MINER_COOLDOWN_TTL_READY = 120.0
_MINER_COOLDOWN_TTL_ACTIVE = 30.0
_SUBMIT_DISK = Path(__file__).resolve().parent.parent / ".cache" / "submit_times.json"


def set_http_client(client: httpx.AsyncClient) -> None:
    global _shared_client
    _shared_client = client


def _client() -> httpx.AsyncClient:
    if _shared_client is not None:
        return _shared_client
    return httpx.AsyncClient(
        timeout=httpx.Timeout(30.0, connect=10.0),
        limits=httpx.Limits(max_connections=24, max_keepalive_connections=16),
        headers=ORO_HEADERS,
    )


async def _request_json(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    *,
    json_body: dict | None = None,
) -> Any:
    last_exc: Exception | None = None
    for attempt in range(_MAX_RETRIES):
        try:
            if method == "GET":
                response = await client.get(f"{ORO_API}{path}")
            else:
                response = await client.post(f"{ORO_API}{path}", json=json_body)
            if response.status_code in _RETRYABLE_STATUS and attempt < _MAX_RETRIES - 1:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
                await asyncio.sleep(min(delay, 30.0))
                continue
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            last_exc = exc
            if exc.response.status_code in _RETRYABLE_STATUS and attempt < _MAX_RETRIES - 1:
                await asyncio.sleep(min(2**attempt, 30.0))
                continue
            raise
    if last_exc:
        raise last_exc
    raise RuntimeError("request failed")


async def _get(client: httpx.AsyncClient, path: str) -> Any:
    return await _request_json(client, "GET", path)


async def _post(client: httpx.AsyncClient, path: str, body: dict) -> Any:
    return await _request_json(client, "POST", path, json_body=body)


async def fetch_dashboard(leaderboard_limit: int = DEFAULT_LEADERBOARD_LIMIT) -> dict[str, Any]:
    limit = max(10, min(500, leaderboard_limit))
    client = _client()
    own = _shared_client is None
    try:
        suite = await _get(client, "/v1/public/suites/current")
        suite_id = suite["suite_id"]
        (
            top,
            leaderboard,
            race,
            running,
            pending,
            validators,
            top_history,
            race_history,
        ) = await asyncio.gather(
            _get(client, "/v1/public/top"),
            _get(client, f"/v1/public/leaderboard?limit={limit}&offset=0"),
            _get(client, "/v1/public/races/current"),
            _get(client, "/v1/public/evaluations/running"),
            _get(client, "/v1/public/evaluations/pending"),
            _get(client, "/v1/public/validators"),
            _get(client, f"/v1/public/top/history?suite_id={suite_id}"),
            _get(client, "/v1/public/races/history?limit=100&offset=0"),
        )
    finally:
        if own:
            await client.aclose()

    return {
        "suite": suite,
        "top": top,
        "leaderboard": leaderboard,
        "race": race,
        "running": running,
        "pending": pending,
        "validators": validators,
        "top_history": top_history,
        "race_history": race_history,
    }


def _race_list_item(item: dict[str, Any], *, is_current: bool = False) -> dict[str, Any]:
    return {
        "race_id": item["race_id"],
        "race_number": item["race_number"],
        "status": item["status"],
        "qualifying_threshold": item.get("qualifying_threshold"),
        "winner_agent_name": item.get("winner_agent_name"),
        "winner_score": item.get("winner_score"),
        "qualifier_count": item.get("qualifier_count"),
        "qualifying_closes_at": item.get("qualifying_closes_at"),
        "race_completed_at": item.get("race_completed_at"),
        "is_current": is_current,
    }


async def fetch_race_list() -> list[dict[str, Any]]:
    """Build race list from history and/or current; tolerate partial upstream failures."""
    client = _client()
    own = _shared_client is None
    current_payload: dict[str, Any] | None = None
    history_payload: dict[str, Any] | None = None
    errors: list[Exception] = []

    async def load_current() -> None:
        nonlocal current_payload
        try:
            current_payload = await _get(client, "/v1/public/races/current")
        except Exception as exc:
            errors.append(exc)

    async def load_history() -> None:
        nonlocal history_payload
        try:
            history_payload = await _get(
                client, "/v1/public/races/history?limit=100&offset=0"
            )
        except Exception as exc:
            errors.append(exc)

    try:
        await asyncio.gather(load_current(), load_history())
    finally:
        if own:
            await client.aclose()

    by_number: dict[int, dict[str, Any]] = {}
    for item in (history_payload or {}).get("races", []):
        by_number[item["race_number"]] = _race_list_item(item)

    current_race = (current_payload or {}).get("race")
    if current_race:
        by_number[current_race["race_number"]] = _race_list_item(
            current_race, is_current=True
        )

    if not by_number:
        if errors:
            raise errors[0]
        return []

    current_number = current_race["race_number"] if current_race else None
    races = sorted(by_number.values(), key=lambda r: r["race_number"], reverse=True)
    for r in races:
        if current_number is not None:
            r["is_current"] = r["race_number"] == current_number
        else:
            r.setdefault("is_current", False)
    if current_number is None and races:
        races[0]["is_current"] = True
    return races


async def fetch_race_detail(race_id: str) -> dict[str, Any]:
    client = _client()
    own = _shared_client is None
    try:
        return await _get(client, f"/v1/public/races/{race_id}")
    finally:
        if own:
            await client.aclose()


async def fetch_race_by_number(race_number: int) -> dict[str, Any]:
    races = await fetch_race_list()
    match = next((r for r in races if r["race_number"] == race_number), None)
    if not match:
        raise ValueError(f"Race #{race_number} not found")
    detail = await fetch_race_detail(match["race_id"])
    detail["list_meta"] = match
    return detail


async def fetch_leaderboard_page(
    client: httpx.AsyncClient, offset: int, limit: int = LEADERBOARD_PAGE_SIZE
) -> dict[str, Any]:
    limit = max(1, min(500, limit))
    return await _get(client, f"/v1/public/leaderboard?limit={limit}&offset={offset}")


async def fetch_full_leaderboard(max_entries: int | None = None) -> dict[str, Any]:
    """Fetch all leaderboard pages in parallel (much faster than sequential)."""
    client = _client()
    own = _shared_client is None
    sem = asyncio.Semaphore(PARALLEL_PAGE_LIMIT)

    try:
        first = await fetch_leaderboard_page(client, 0, LEADERBOARD_PAGE_SIZE)
        total = first["total"]
        target = min(total, max_entries) if max_entries else total
        entries = list(first["entries"])

        if len(entries) < target:
            offsets = list(range(LEADERBOARD_PAGE_SIZE, target, LEADERBOARD_PAGE_SIZE))

            async def fetch_off(off: int) -> list[dict[str, Any]]:
                async with sem:
                    page = await fetch_leaderboard_page(
                        client, off, min(LEADERBOARD_PAGE_SIZE, target - off)
                    )
                    return page.get("entries", [])

            chunks = await asyncio.gather(*[fetch_off(o) for o in offsets])
            for chunk in chunks:
                entries.extend(chunk)
                if len(entries) >= target:
                    break

        entries = entries[:target]
        return {
            "total": total,
            "fetched": len(entries),
            "suite": first["suite"],
            "entries": entries,
        }
    finally:
        if own:
            await client.aclose()


def index_by_hotkey(entries: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    idx: dict[str, list[dict[str, Any]]] = {}
    for e in entries:
        key = e["miner_hotkey"].lower()
        idx.setdefault(key, []).append(e)
    return idx


def aggregate_miners(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[str, dict[str, Any]] = {}

    for e in entries:
        hk = e["miner_hotkey"]
        if hk not in buckets:
            buckets[hk] = {
                "miner_hotkey": hk,
                "agents": [],
                "best_final_score": 0.0,
                "best_rank": e.get("rank", 999999),
                "agent_count": 0,
                "is_miner_banned": False,
                "has_active_qualifier": False,
                "has_current_top": False,
            }
        m = buckets[hk]
        m["agents"].append(e)
        m["agent_count"] += 1
        m["best_final_score"] = max(m["best_final_score"], e.get("final_score") or 0)
        m["best_rank"] = min(m["best_rank"], e.get("rank", 999999))
        if e.get("is_miner_banned"):
            m["is_miner_banned"] = True
        if e.get("is_active_qualifier"):
            m["has_active_qualifier"] = True
        if e.get("is_current_top"):
            m["has_current_top"] = True

    for m in buckets.values():
        m["agents"].sort(key=lambda a: a.get("final_score") or 0, reverse=True)

    return sorted(buckets.values(), key=lambda m: m["best_final_score"], reverse=True)


def _pick_latest_agent(agents: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Highest version on the leaderboard (latest submission)."""
    if not agents:
        return None
    return max(agents, key=lambda a: a.get("version_number") or 0)


def _load_submit_disk_cache() -> dict[str, str | None]:
    if not _SUBMIT_DISK.exists():
        return {}
    try:
        payload = json.loads(_SUBMIT_DISK.read_text(encoding="utf-8"))
        return payload.get("by_hotkey") or {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_submit_disk_cache(by_hotkey: dict[str, str | None]) -> None:
    try:
        _SUBMIT_DISK.parent.mkdir(parents=True, exist_ok=True)
        _SUBMIT_DISK.write_text(
            json.dumps(
                {"by_hotkey": by_hotkey, "saved_at": time.time()},
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
    except OSError:
        pass


def _max_iso_timestamp(values: list[str | None]) -> str | None:
    best: str | None = None
    best_ms = -1.0
    for raw in values:
        if not raw:
            continue
        text = str(raw).strip()
        if not text:
            continue
        if text.endswith("Z") or "+" in text[10:]:
            normalized = text
        else:
            normalized = f"{text}Z"
        try:
            ms = datetime.fromisoformat(normalized.replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        if ms > best_ms:
            best_ms = ms
            best = raw
    return best


def _miner_cooldown_cache_ttl(fields: dict[str, Any]) -> float:
    if fields.get("can_submit") is False:
        return _MINER_COOLDOWN_TTL_ACTIVE
    return _MINER_COOLDOWN_TTL_READY


def _miner_cooldown_cache_fresh(hk: str, fields: dict[str, Any], *, at: float) -> bool:
    return (time.time() - at) < _miner_cooldown_cache_ttl(fields)


async def _fetch_miner_cooldown(
    client: httpx.AsyncClient,
    miner_hotkey: str,
    *,
    force_refresh: bool = False,
    network: bool = True,
) -> dict[str, Any] | None:
    """Authoritative submit cooldown from ORO miner API (requires local wallet)."""
    hk = (miner_hotkey or "").lower()
    if not hk:
        return None

    now = time.time()
    cached = _MINER_COOLDOWN_CACHE.get(hk)
    if cached and (not force_refresh or not network):
        if _miner_cooldown_cache_fresh(hk, cached[0], at=cached[1]):
            return cached[0]

    if not network:
        return cached[0] if cached else None

    loaded = load_keypair(miner_hotkey)
    if not loaded:
        return None

    ss58, keypair = loaded
    headers = {**ORO_HEADERS, **build_auth_headers(ss58, keypair)}
    stale = cached
    try:
        response = await client.get(f"{ORO_API}/v1/miner/agents", headers=headers)
        if response.status_code in _RETRYABLE_STATUS:
            if stale:
                return stale[0]
            return None
        response.raise_for_status()
        parsed = parse_miner_agents_response(response.json())
        _MINER_COOLDOWN_CACHE[hk] = (parsed, now)
        return parsed
    except Exception:
        if stale:
            return stale[0]
        return None


async def _fetch_agent_submitted_at(
    client: httpx.AsyncClient, agent_version_id: str
) -> str | None:
    now = time.time()
    cached = _SUBMIT_STATUS_CACHE.get(agent_version_id)
    if cached and now - cached[1] < _SUBMIT_STATUS_TTL:
        return cached[0]

    try:
        status = await _get(
            client, f"/v1/public/agent-versions/{agent_version_id}/status"
        )
        submitted = status.get("submitted_at")
        if submitted:
            _SUBMIT_STATUS_CACHE[agent_version_id] = (submitted, now)
            return submitted
    except Exception:
        pass
    return None


def _apply_cooldown_fields(miner: dict[str, Any], fields: dict[str, Any]) -> None:
    if "can_submit" in fields:
        miner["can_submit"] = fields["can_submit"]
    next_allowed = fields.get("next_allowed_at")
    if next_allowed:
        miner["next_allowed_at"] = next_allowed
    else:
        miner.pop("next_allowed_at", None)
    if fields.get("last_submit_at"):
        miner["last_submit_at"] = fields["last_submit_at"]
    if fields.get("source"):
        miner["cooldown_source"] = fields["source"]
    elif fields.get("can_submit") is not None or next_allowed:
        miner["cooldown_source"] = "oro_api"


async def attach_miner_submit_times(
    miners: list[dict[str, Any]],
    *,
    force_refresh: bool = False,
    fast: bool = False,
) -> None:
    """Attach submit/cooldown fields from ORO miner API or public status endpoints."""
    disk = _load_submit_disk_cache()
    client = _client()
    own = _shared_client is None
    sem = asyncio.Semaphore(2 if fast else 3)
    disk_dirty = False

    async def one(miner: dict[str, Any]) -> None:
        nonlocal disk_dirty
        hk = (miner.get("miner_hotkey") or "").lower()
        agents = miner.get("agents") or []

        disk_rec = get_cooldown_record(hk)
        if disk_rec:
            apply_cooldown_record(miner, disk_rec)

        cached_cd = _MINER_COOLDOWN_CACHE.get(hk)
        if cached_cd:
            _apply_cooldown_fields(miner, cached_cd[0])
        if (
            not force_refresh
            and cached_cd
            and _miner_cooldown_cache_fresh(hk, cached_cd[0], at=cached_cd[1])
        ):
            if hk and not miner.get("last_submit_at") and disk.get(hk):
                miner["last_submit_at"] = disk[hk]
            return

        if hk and disk.get(hk) and not miner.get("last_submit_at"):
            miner["last_submit_at"] = disk[hk]

        async with sem:
            cooldown = await _fetch_miner_cooldown(
                client,
                miner.get("miner_hotkey") or "",
                force_refresh=force_refresh,
                network=not fast,
            )
            if cooldown:
                _apply_cooldown_fields(miner, cooldown)
                persist_cooldown_record(
                    miner.get("miner_hotkey") or hk,
                    cooldown,
                    source="oro_api",
                )
                if hk and cooldown.get("last_submit_at"):
                    disk[hk] = cooldown["last_submit_at"]
                    disk_dirty = True
                return

            if fast:
                if not miner.get("last_submit_at") and hk:
                    miner["last_submit_at"] = disk.get(hk)
                return

            stale_cd = _MINER_COOLDOWN_CACHE.get(hk)
            if stale_cd:
                _apply_cooldown_fields(miner, stale_cd[0])
                return

            if not agents:
                if disk_rec:
                    return
                miner["last_submit_at"] = disk.get(hk)
                return

            had_authoritative = (
                miner.get("can_submit") is not None or miner.get("next_allowed_at")
            )
            submitted_times: list[str | None] = []
            for agent in agents:
                agent_id = agent.get("agent_version_id")
                if not agent_id:
                    continue
                if agent.get("submitted_at"):
                    submitted_times.append(agent["submitted_at"])
                    continue
                cached = _SUBMIT_STATUS_CACHE.get(agent_id)
                if cached and time.time() - cached[1] < _SUBMIT_STATUS_TTL:
                    submitted_times.append(cached[0])
                else:
                    submitted_times.append(await _fetch_agent_submitted_at(client, agent_id))

            last_submit = _max_iso_timestamp(submitted_times + [disk.get(hk)])
            miner["last_submit_at"] = last_submit
            if not had_authoritative:
                miner.pop("can_submit", None)
                miner.pop("next_allowed_at", None)
                miner["cooldown_source"] = "estimated"
            if hk and last_submit:
                disk[hk] = last_submit
                disk_dirty = True

    pending: list[dict[str, Any]] = []
    for miner in miners:
        hk = (miner.get("miner_hotkey") or "").lower()
        cached_cd = _MINER_COOLDOWN_CACHE.get(hk)
        if cached_cd:
            _apply_cooldown_fields(miner, cached_cd[0])
        if (
            not force_refresh
            and cached_cd
            and _miner_cooldown_cache_fresh(hk, cached_cd[0], at=cached_cd[1])
        ):
            continue
        pending.append(miner)

    try:
        if pending:
            await asyncio.gather(*(one(m) for m in pending))
    finally:
        if own:
            await client.aclose()
        if disk_dirty:
            _save_submit_disk_cache(disk)


async def attach_agent_submitted_times(
    miners: list[dict[str, Any]],
    *,
    max_concurrent: int = 8,
) -> None:
    """Attach submitted_at to each agent from ORO public status."""
    client = _client()
    own = _shared_client is None
    sem = asyncio.Semaphore(max_concurrent)

    async def one(agent: dict[str, Any]) -> None:
        agent_id = agent.get("agent_version_id")
        if not agent_id or agent.get("submitted_at"):
            return
        async with sem:
            submitted = await _fetch_agent_submitted_at(client, agent_id)
            if submitted:
                agent["submitted_at"] = submitted

    agents: list[dict[str, Any]] = []
    for miner in miners:
        agents.extend(miner.get("agents") or [])

    try:
        if agents:
            await asyncio.gather(*(one(a) for a in agents))
    finally:
        if own:
            await client.aclose()


async def enrich_agent_entries(
    entries: list[dict[str, Any]],
    *,
    max_concurrent: int = 8,
    include_code: bool = False,
) -> list[dict[str, Any]]:
    """Attach live status; code URLs only when include_code=True (slow)."""
    if not entries:
        return []

    client = _client()
    own = _shared_client is None
    sem = asyncio.Semaphore(max_concurrent)

    async def enrich_one(entry: dict[str, Any]) -> dict[str, Any]:
        agent_id = entry["agent_version_id"]
        async with sem:
            try:
                status = await _get(
                    client, f"/v1/public/agent-versions/{agent_id}/status"
                )
                row = {**entry, "status_detail": status}
                if status.get("submitted_at"):
                    row["submitted_at"] = status["submitted_at"]
                if include_code and status.get("release_state") == "RELEASED":
                    try:
                        art = await _post(
                            client,
                            "/v1/public/artifacts/download-url",
                            {
                                "agent_version_id": agent_id,
                                "artifact_type": "AGENT_CODE",
                            },
                        )
                        row["code_download_url"] = art.get("download_url")
                    except Exception as exc:
                        row["code_error"] = str(exc)
                return row
            except Exception as exc:
                return {**entry, "enrich_error": str(exc)}

    try:
        return list(await asyncio.gather(*(enrich_one(e) for e in entries)))
    finally:
        if own:
            await client.aclose()


def _problem_cell_status(validator_rows: list[dict[str, Any]]) -> str:
    """Map validator results for one problem to pass | fail | eliminated | pending."""
    if not validator_rows:
        return "pending"
    statuses = [v.get("status") for v in validator_rows if v.get("status")]
    if not statuses:
        return "pending"
    if any(s in ("INVALIDATED", "ELIMINATED") for s in statuses):
        return "eliminated"
    if any(s in ("RUNNING", "PENDING", "QUEUED", "IN_PROGRESS", "EVALUATING") for s in statuses):
        return "pending"
    if any(s == "SUCCESS" for s in statuses):
        return "pass"
    if any(s in ("FAILED", "TIMED_OUT", "FAILURE", "ERROR") for s in statuses):
        return "fail"
    return "fail"


def _runs_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        return list(payload.get("runs") or [])
    return []


def _race_run_ids(
    runs: list[dict[str, Any]], race_number: int, race_id: str | None
) -> set[str]:
    ids: set[str] = set()
    for r in runs:
        if r.get("phase") != "RACE":
            continue
        if r.get("race_number") == race_number:
            ids.add(r["eval_run_id"])
        elif race_id and r.get("race_id") == race_id:
            ids.add(r["eval_run_id"])
    return ids


def _problem_belongs_to_race(problem: dict[str, Any], race_id: str | None) -> bool:
    prob_race = problem.get("race_id")
    if race_id:
        return prob_race == race_id
    return prob_race is not None


async def fetch_agent_evaluation_for_race(
    agent_version_id: str,
    race_number: int,
    *,
    race_id: str | None = None,
) -> dict[str, Any]:
    """Per-category problem grid for a race (Product / Shop / Voucher)."""
    client = _client()
    own = _shared_client is None
    try:
        problems_payload, runs_payload = await asyncio.gather(
            _get(client, f"/v1/public/agent-versions/{agent_version_id}/problems"),
            _get(client, f"/v1/public/agent-versions/{agent_version_id}/runs"),
        )
    finally:
        if own:
            await client.aclose()

    runs = _runs_list(runs_payload)
    run_ids = _race_run_ids(runs, race_number, race_id)

    by_category: dict[str, list[dict[str, str]]] = {
        "Product": [],
        "Shop": [],
        "Voucher": [],
    }

    for problem in problems_payload.get("problems", []):
        if problem.get("phase") != "RACE":
            continue
        if race_id and not _problem_belongs_to_race(problem, race_id):
            continue
        cat = problem.get("category") or "Other"
        if cat not in by_category:
            by_category[cat] = []
        matching = [
            v
            for v in problem.get("validator_results") or []
            if v.get("eval_run_id") in run_ids
        ]
        if not matching and race_id and problem.get("race_id") == race_id:
            matching = list(problem.get("validator_results") or [])
        if matching:
            status = _problem_cell_status(matching)
        elif race_id and problem.get("race_id") == race_id:
            status = "pending"
        elif run_ids:
            status = "pending"
        else:
            continue
        by_category[cat].append(
            {
                "problem_id": problem.get("problem_id"),
                "status": status,
            }
        )

    categories_out = []
    for name in ("Product", "Shop", "Voucher"):
        cells = sorted(by_category.get(name, []), key=lambda c: c.get("problem_id") or "")
        cells = cells[:10]
        passed = sum(1 for c in cells if c["status"] == "pass")
        total = len(cells) or 10
        categories_out.append(
            {
                "name": name,
                "passed": passed,
                "total": total,
                "pct": round((passed / total) * 100) if total else 0,
                "cells": cells,
            }
        )

    return {
        "agent_version_id": agent_version_id,
        "race_number": race_number,
        "race_id": race_id,
        "categories": categories_out,
    }


async def fetch_agent_source_code(agent_version_id: str) -> dict[str, Any]:
    """Download agent zip and return concatenated source text."""
    client = _client()
    own = _shared_client is None
    try:
        status = await _get(
            client, f"/v1/public/agent-versions/{agent_version_id}/status"
        )
        if status.get("release_state") != "RELEASED":
            return {
                "agent_version_id": agent_version_id,
                "released": False,
                "code": None,
                "message": "Source not released yet",
                "code_available_at": status.get("code_available_at"),
            }

        art = await _post(
            client,
            "/v1/public/artifacts/download-url",
            {
                "agent_version_id": agent_version_id,
                "artifact_type": "AGENT_CODE",
            },
        )
        url = art.get("download_url")
        if not url:
            return {
                "agent_version_id": agent_version_id,
                "released": True,
                "code": None,
                "message": "Download URL unavailable",
            }

        response = await client.get(url)
        response.raise_for_status()
        raw = response.content

        text_parts: list[str] = []
        max_total_chars = 8_000_000
        total_chars = 0
        source_exts = (
            ".py",
            ".txt",
            ".md",
            ".json",
            ".yaml",
            ".yml",
            ".toml",
            ".js",
            ".ts",
        )

        def _append_snippet(name: str, data: bytes) -> None:
            nonlocal total_chars
            try:
                snippet = data.decode("utf-8", errors="replace")
            except Exception:
                return
            if total_chars >= max_total_chars:
                return
            remaining = max_total_chars - total_chars
            if len(snippet) > remaining:
                snippet = snippet[:remaining] + "\n\n... (archive size limit reached)\n"
            total_chars += len(snippet)
            text_parts.append(f"# === {name} ===\n{snippet}")

        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                names = sorted(
                    n
                    for n in zf.namelist()
                    if not n.endswith("/") and n.endswith(source_exts)
                )
                for name in names[:80]:
                    try:
                        _append_snippet(name, zf.read(name))
                    except Exception:
                        continue
        except zipfile.BadZipFile:
            if raw[:2] not in (b"\x1f\x8b", b"PK"):
                _append_snippet("agent.py", raw)

        code = "\n\n".join(text_parts) if text_parts else None
        return {
            "agent_version_id": agent_version_id,
            "released": True,
            "code": code,
            "files": len(text_parts),
            "message": None if code else "No readable source files in archive",
        }
    finally:
        if own:
            await client.aclose()


async def fetch_running_evaluations() -> list[dict[str, Any]]:
    client = _client()
    own = _shared_client is None
    try:
        payload = await _get(client, "/v1/public/evaluations/running")
        return payload if isinstance(payload, list) else []
    finally:
        if own:
            await client.aclose()


async def fetch_agents_evaluation_for_race(
    agent_version_ids: list[str],
    race_number: int,
    *,
    race_id: str | None = None,
) -> dict[str, dict[str, Any]]:
    sem = asyncio.Semaphore(5)

    async def one(aid: str) -> tuple[str, dict[str, Any]]:
        async with sem:
            try:
                data = await fetch_agent_evaluation_for_race(
                    aid, race_number, race_id=race_id
                )
                return aid, data
            except Exception as exc:
                return aid, {
                    "agent_version_id": aid,
                    "race_number": race_number,
                    "race_id": race_id,
                    "categories": [],
                    "error": str(exc),
                }

    pairs = await asyncio.gather(*(one(aid) for aid in agent_version_ids if aid))
    return dict(pairs)


async def fetch_agent_version_full(agent_version_id: str) -> dict[str, Any]:
    client = _client()
    own = _shared_client is None
    try:
        detail, status, runs = await asyncio.gather(
            _get(client, f"/v1/public/agent-versions/{agent_version_id}"),
            _get(client, f"/v1/public/agent-versions/{agent_version_id}/status"),
            _get(client, f"/v1/public/agent-versions/{agent_version_id}/runs"),
        )
        code_url = None
        code_error = None
        if status.get("release_state") == "RELEASED":
            try:
                art = await _post(
                    client,
                    "/v1/public/artifacts/download-url",
                    {
                        "agent_version_id": agent_version_id,
                        "artifact_type": "AGENT_CODE",
                    },
                )
                code_url = art.get("download_url")
            except Exception as exc:
                code_error = str(exc)
        return {
            "detail": detail,
            "status": status,
            "runs": runs,
            "code_download_url": code_url,
            "code_error": code_error,
        }
    finally:
        if own:
            await client.aclose()
