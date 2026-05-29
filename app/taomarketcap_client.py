"""SN15 registration cost from taomarketcap.com."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import httpx

TMC_REGISTRATION_PAGE = "https://taomarketcap.com/subnets/15/registration?query=187"
TMC_NEURONS_URL = "https://api.taomarketcap.com/internal/v1/subnets/neurons/15/"
NETUID = 15
RAO = 1_000_000_000
# From TaoMarketCap registration page frontend bundle (53849.Ae)
TMC_BLOCK_SEC = 11.997
TMC_RAO = RAO
USER_AGENT = "SN15-ORO-Dashboard/1.0 (metrics)"
_DISK_CACHE = Path(__file__).resolve().parent.parent / ".cache" / "reg_cost.json"
_UID_CACHE = Path(__file__).resolve().parent.parent / ".cache" / "tmc_hotkey_uids.json"
_DISK_TTL_SEC = 30.0
_UID_CACHE_TTL_SEC = 60.0

_tmc_client: httpx.AsyncClient | None = None


def _rao_to_tao(rao: int | str) -> float:
    return int(rao) / RAO


def _fmt_tao(value: float, *, places: int = 4) -> str:
    text = f"{value:.{places}f}".rstrip("0").rstrip(".")
    return text or "0"


def set_http_client(client: httpx.AsyncClient) -> None:
    global _tmc_client
    _tmc_client = client


def _client() -> httpx.AsyncClient:
    if _tmc_client is not None:
        return _tmc_client
    return httpx.AsyncClient(
        timeout=httpx.Timeout(12.0, connect=5.0),
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
    )


def load_disk_registration_cost() -> dict[str, Any] | None:
    """Last saved TaoMarketCap reg cost (no network)."""
    return _load_disk_cache()


def _load_disk_cache() -> dict[str, Any] | None:
    if not _DISK_CACHE.exists():
        return None
    try:
        payload = json.loads(_DISK_CACHE.read_text(encoding="utf-8"))
        saved_at = float(payload.get("saved_at") or 0)
        if time.time() - saved_at > _DISK_TTL_SEC:
            return None
        data = payload.get("data")
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None


def _save_disk_cache(data: dict[str, Any]) -> None:
    try:
        _DISK_CACHE.parent.mkdir(parents=True, exist_ok=True)
        _DISK_CACHE.write_text(
            json.dumps({"saved_at": time.time(), "data": data}, separators=(",", ":")),
            encoding="utf-8",
        )
    except OSError:
        pass


def _parse_next_data(html: str) -> dict[str, Any]:
    import re

    match = re.search(
        r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',
        html,
        re.DOTALL,
    )
    if not match:
        raise ValueError("Missing __NEXT_DATA__ on TaoMarketCap page")
    return json.loads(match.group(1))


def _burn_rao_from_dehydrated(data: dict[str, Any]) -> int | None:
    """Read current subnet burn (registration cost) from React Query dehydrated state."""
    queries = (
        data.get("props", {})
        .get("pageProps", {})
        .get("dehydratedState", {})
        .get("queries", [])
    )
    best: int | None = None
    for query in queries:
        qk = query.get("queryKey")
        if isinstance(qk, list) and qk:
            head = str(qk[0]).lower()
            if "subnet" not in head and "registration" not in head:
                continue
        snapshot = (query.get("state") or {}).get("data") or {}
        latest = snapshot.get("latest_snapshot") or snapshot
        burn = latest.get("burn")
        if burn is not None:
            best = int(burn)
            break
        dtao = latest.get("dtao") or {}
        next_burn = dtao.get("next_burn")
        if next_burn is not None:
            best = int(next_burn)
            break
    return best


def _payload_from_burn(burn_rao: int) -> dict[str, Any]:
    tao = _rao_to_tao(burn_rao)
    return {
        "netuid": NETUID,
        "registration_cost_rao": burn_rao,
        "registration_cost_tao": tao,
        "registration_cost": _fmt_tao(tao),
        "registration_page_url": TMC_REGISTRATION_PAGE,
        "source": "taomarketcap",
    }


async def fetch_sn15_registration_cost(*, use_disk_cache: bool = True) -> dict[str, Any]:
    """
    Return SN15 registration cost (TAO) from TaoMarketCap registration page.
  """
    if use_disk_cache:
        cached = _load_disk_cache()
        if cached:
            return cached

    own_client = _tmc_client is None
    client = _client()
    try:
        response = await client.get(TMC_REGISTRATION_PAGE)
        response.raise_for_status()
        html = response.text
    finally:
        if own_client:
            await client.aclose()

    data = _parse_next_data(html)
    burn_rao = _burn_rao_from_dehydrated(data)
    if burn_rao is None:
        raise RuntimeError("Could not parse registration burn from TaoMarketCap")

    payload = _payload_from_burn(burn_rao)
    _save_disk_cache(payload)
    return payload


def tmc_registration_url_for_uid(uid: int | str | None) -> str:
    base = "https://taomarketcap.com/subnets/15/registration"
    if uid is None or uid == "":
        return base
    return f"{base}?query={int(uid)}"


def _emission_rao(row: dict[str, Any]) -> float:
    return float(row.get("emission") or 0) / TMC_RAO


def _immunity_end_ms(row: dict[str, Any]) -> float | None:
    ts = row.get("registration_block_time")
    if not ts:
        return None
    from datetime import datetime, timezone, timedelta

    text = str(ts).strip().replace("Z", "+00:00")
    try:
        reg = datetime.fromisoformat(text)
    except ValueError:
        return None
    if reg.tzinfo is None:
        reg = reg.replace(tzinfo=timezone.utc)
    period = float(row.get("immunity_period") or 0)
    end = reg + timedelta(seconds=period * TMC_BLOCK_SEC)
    return end.timestamp() * 1000


def _in_immunity(row: dict[str, Any], now_ms: float) -> bool:
    end_ms = _immunity_end_ms(row)
    return end_ms is not None and end_ms > now_ms


def _to_be_removed_sort_key(row: dict[str, Any]) -> tuple[Any, ...]:
    """Comparator N from TaoMarketCap 'To be Removed' tab."""
    return (
        _emission_rao(row),
        row.get("block_at_registration") or 0,
        row.get("uid") if row.get("uid") is not None else 999999,
    )


def _ordered_registered_uids_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Registered UIDs tab: # by registration_block_time descending (newest first)."""
    valid = [r for r in rows if isinstance(r, dict) and r.get("hotkey") and r.get("uid") is not None]
    return sorted(
        valid,
        key=lambda r: (
            r.get("registration_block_time") or "",
            r.get("block_at_registration") or 0,
            int(r.get("uid") or 0),
        ),
        reverse=True,
    )


def _ordered_to_be_removed_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """To be Removed tab: non-immune first, then immune; emission asc, block asc, uid asc."""
    from datetime import datetime, timezone

    valid = [r for r in rows if isinstance(r, dict) and r.get("hotkey") and r.get("uid") is not None]
    now_ms = datetime.now(timezone.utc).timestamp() * 1000
    non_immune = [r for r in valid if not _in_immunity(r, now_ms)]
    immune = [r for r in valid if _in_immunity(r, now_ms)]
    non_immune.sort(key=_to_be_removed_sort_key)
    immune.sort(key=_to_be_removed_sort_key)
    return non_immune + immune


def _index_maps_from_ordered(
    ordered: list[dict[str, Any]],
) -> tuple[dict[str, int], dict[str, int]]:
    uid_by_hotkey: dict[str, int] = {}
    index_by_hotkey: dict[str, int] = {}
    for i, row in enumerate(ordered, start=1):
        key = str(row["hotkey"]).lower()
        uid_by_hotkey[key] = int(row["uid"])
        index_by_hotkey[key] = i
    return uid_by_hotkey, index_by_hotkey


def _build_registration_maps(
    rows: list[dict[str, Any]],
) -> tuple[dict[str, int], dict[str, int], int, int]:
    """
    TaoMarketCap default registration table "#" column ("To be Removed" tab):
    non-immune miners first, then immune; sorted by emission, block_at_registration, uid.
    Verified against live taomarketcap.com/subnets/15/registration scrape.
    """
    if not rows:
        return {}, {}, 0, 0

    ordered = _ordered_to_be_removed_rows(rows)
    uid_by_hotkey, index_by_hotkey = _index_maps_from_ordered(ordered)
    return uid_by_hotkey, index_by_hotkey, len(ordered), len(ordered)


def _load_tmc_neurons_cache() -> tuple[dict[str, int], dict[str, int], int, int] | None:
    if not _UID_CACHE.exists():
        return None
    try:
        payload = json.loads(_UID_CACHE.read_text(encoding="utf-8"))
        saved_at = float(payload.get("saved_at") or 0)
        if time.time() - saved_at > _UID_CACHE_TTL_SEC:
            return None
        by_hotkey = payload.get("by_hotkey")
        if not isinstance(by_hotkey, dict):
            return None

        uid_by_hotkey: dict[str, int] = {}
        index_by_hotkey: dict[str, int] = {}
        for hk, entry in by_hotkey.items():
            key = str(hk).lower()
            if isinstance(entry, dict):
                if entry.get("uid") is not None:
                    uid_by_hotkey[key] = int(entry["uid"])
                if entry.get("registration_index") is not None:
                    index_by_hotkey[key] = int(entry["registration_index"])
            elif entry is not None:
                uid_by_hotkey[key] = int(entry)

        index_total = int(payload.get("registration_index_total") or len(index_by_hotkey))
        neuron_total = int(payload.get("neuron_total") or len(uid_by_hotkey))
        return uid_by_hotkey, index_by_hotkey, index_total, neuron_total
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None


def _save_tmc_neurons_cache(
    uid_by_hotkey: dict[str, int],
    index_by_hotkey: dict[str, int],
    *,
    index_total: int,
    neuron_total: int,
) -> None:
    try:
        _UID_CACHE.parent.mkdir(parents=True, exist_ok=True)
        keys = set(uid_by_hotkey) | set(index_by_hotkey)
        by_hotkey: dict[str, dict[str, int]] = {}
        for key in keys:
            entry: dict[str, int] = {}
            if key in uid_by_hotkey:
                entry["uid"] = uid_by_hotkey[key]
            if key in index_by_hotkey:
                entry["registration_index"] = index_by_hotkey[key]
            if entry:
                by_hotkey[key] = entry
        _UID_CACHE.write_text(
            json.dumps(
                {
                    "saved_at": time.time(),
                    "by_hotkey": by_hotkey,
                    "registration_index_total": index_total,
                    "neuron_total": neuron_total,
                },
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
    except OSError:
        pass


async def _fetch_tmc_neuron_rows(*, use_disk_cache: bool = True) -> list[dict[str, Any]]:
    if use_disk_cache:
        cached = _load_tmc_neurons_cache()
        if cached is not None:
            uid_by_hotkey, _, _, _ = cached
            return [{"hotkey": hk, "uid": uid} for hk, uid in uid_by_hotkey.items()]

    own_client = _tmc_client is None
    client = _client()
    try:
        response = await client.get(
            TMC_NEURONS_URL,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        response.raise_for_status()
        rows = response.json()
    finally:
        if own_client:
            await client.aclose()

    if not isinstance(rows, list):
        return []

    uid_by_hotkey, index_by_hotkey, index_total, neuron_total = _build_registration_maps(rows)
    _save_tmc_neurons_cache(
        uid_by_hotkey,
        index_by_hotkey,
        index_total=index_total,
        neuron_total=neuron_total,
    )
    return rows


async def fetch_sn15_tmc_registration_data(
    *, use_disk_cache: bool = True
) -> tuple[dict[str, int], dict[str, int], int, int]:
    """
    TaoMarketCap SN15 registration page data.
    Returns (uid_by_hotkey, registration_index_by_hotkey, index_total, neuron_total).
    """
    if use_disk_cache:
        cached = _load_tmc_neurons_cache()
        if cached is not None:
            return cached

    rows = await _fetch_tmc_neuron_rows(use_disk_cache=False)
    return _build_registration_maps(rows)


async def fetch_sn15_hotkey_uid_map(*, use_disk_cache: bool = True) -> dict[str, int]:
    """
    Map hotkey (lowercase SS58) -> subnet UID from TaoMarketCap registered neurons.
    Same source as https://taomarketcap.com/subnets/15/registration
    """
    uid_by_hotkey, _, _, _ = await fetch_sn15_tmc_registration_data(
        use_disk_cache=use_disk_cache
    )
    return uid_by_hotkey


async def fetch_sn15_active_neurons() -> dict[str, dict[str, Any]]:
    """Active SN15 neurons from TaoMarketCap (uid + registration time per hotkey)."""
    rows = await _fetch_tmc_neuron_rows()
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        hk = row.get("hotkey")
        if not hk:
            continue
        key = str(hk).lower()
        out[key] = {
            "registered_at": row.get("registration_block_time"),
            "uid": row.get("uid"),
        }
    return out
