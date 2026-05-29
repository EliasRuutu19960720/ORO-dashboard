"""Time-series samples for nav metrics (alpha price, registration cost)."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

HISTORY_FILE = Path(__file__).resolve().parent.parent / ".cache" / "metrics_history.json"
MIN_INTERVAL_SEC = 2
MAX_AGE_HOURS = 48
MAX_POINTS = 6000

_lock = asyncio.Lock()


def _load() -> dict[str, list[dict[str, Any]]]:
    if not HISTORY_FILE.exists():
        return {"alpha": [], "reg_cost": [], "tao_usd": []}
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        return {
            "alpha": list(data.get("alpha") or []),
            "reg_cost": list(data.get("reg_cost") or []),
            "tao_usd": list(data.get("tao_usd") or []),
        }
    except (OSError, json.JSONDecodeError):
        return {"alpha": [], "reg_cost": [], "tao_usd": []}


def _save(data: dict[str, list[dict[str, Any]]]) -> None:
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")


def _prune(series: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not series:
        return series
    cutoff = datetime.now(timezone.utc) - timedelta(hours=MAX_AGE_HOURS)
    out: list[dict[str, Any]] = []
    for row in series:
        ts = row.get("t")
        if not ts:
            continue
        try:
            dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        except ValueError:
            continue
        if dt >= cutoff:
            out.append(row)
    if len(out) > MAX_POINTS:
        out = out[-MAX_POINTS:]
    return out


def _append(series: list[dict[str, Any]], value: float) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)
    iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if series:
        last = series[-1]
        try:
            last_dt = datetime.fromisoformat(str(last["t"]).replace("Z", "+00:00"))
            if (now - last_dt).total_seconds() < MIN_INTERVAL_SEC:
                last["v"] = value
                last["t"] = iso
                return series
        except (KeyError, ValueError, TypeError):
            pass
    series.append({"t": iso, "v": value})
    return _prune(series)


async def record_alpha(value_tao: float) -> None:
    async with _lock:
        data = _load()
        data["alpha"] = _append(data["alpha"], float(value_tao))
        _save(data)


async def record_reg_cost(value_tao: float) -> None:
    async with _lock:
        data = _load()
        data["reg_cost"] = _append(data["reg_cost"], float(value_tao))
        _save(data)


async def record_tao_usd(value_usd: float) -> None:
    async with _lock:
        data = _load()
        data["tao_usd"] = _append(data["tao_usd"], float(value_usd))
        _save(data)


async def get_history(metric: str, *, hours: float = 24) -> dict[str, Any]:
    key = metric if metric in ("alpha", "reg_cost", "tao_usd") else ""
    if not key:
        return {"metric": metric, "points": [], "hours": hours}

    async with _lock:
        data = _load()
        series = data.get(key) or []

    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    points: list[dict[str, Any]] = []
    for row in series:
        try:
            dt = datetime.fromisoformat(str(row["t"]).replace("Z", "+00:00"))
            if dt >= cutoff:
                points.append({"t": row["t"], "v": float(row["v"])})
        except (KeyError, ValueError, TypeError):
            continue

    return {
        "metric": key,
        "hours": hours,
        "points": points,
        "count": len(points),
    }
