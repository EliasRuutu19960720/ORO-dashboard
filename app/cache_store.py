"""Leaderboard cache: memory + disk, stale-while-revalidate."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"
LEADERBOARD_FILE = CACHE_DIR / "leaderboard.json"
RACES_FILE = CACHE_DIR / "races.json"
RACE_DETAILS_DIR = CACHE_DIR / "race_details"

MEMORY_TTL_SECONDS = 300
FILE_MAX_AGE_SECONDS = 600


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_ts(iso: str | None) -> datetime | None:
    if not iso:
        return None
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None


def load_disk_leaderboard() -> dict[str, Any] | None:
    if not LEADERBOARD_FILE.exists():
        return None
    try:
        return json.loads(LEADERBOARD_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save_disk_leaderboard(data: dict[str, Any]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    LEADERBOARD_FILE.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")


class LeaderboardCache:
    def __init__(self) -> None:
        self._memory: dict[str, Any] | None = None
        self._memory_at: datetime | None = None
        self._refresh_lock = False

    def memory_fresh(self) -> bool:
        if not self._memory or not self._memory_at:
            return False
        return (_now() - self._memory_at).total_seconds() < MEMORY_TTL_SECONDS

    def get_memory(self) -> dict[str, Any] | None:
        if self.memory_fresh() and self._memory:
            return self._memory
        return None

    def get_sync(self, *, allow_stale: bool = True) -> dict[str, Any] | None:
        mem = self.get_memory()
        if mem:
            return mem
        disk = load_disk_leaderboard()
        if not disk:
            return None
        if allow_stale:
            return disk
        ts = _parse_ts(disk.get("fetched_at"))
        if ts and (_now() - ts).total_seconds() < FILE_MAX_AGE_SECONDS:
            return disk
        return None

    def set(self, data: dict[str, Any]) -> dict[str, Any]:
        data = {**data, "fetched_at": _now().isoformat()}
        self._memory = data
        self._memory_at = _now()
        disk_payload = {k: v for k, v in data.items() if k != "by_hotkey"}
        save_disk_leaderboard(disk_payload)
        return data

    def is_refreshing(self) -> bool:
        return self._refresh_lock

    def mark_refresh_start(self) -> bool:
        if self._refresh_lock:
            return False
        self._refresh_lock = True
        return True

    def mark_refresh_end(self) -> None:
        self._refresh_lock = False


leaderboard_cache = LeaderboardCache()


def _read_json(path: Path) -> Any | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _write_json(path: Path, data: Any) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")


def load_disk_races() -> list[dict[str, Any]] | None:
    payload = _read_json(RACES_FILE)
    if not payload:
        return None
    races = payload.get("races")
    return races if isinstance(races, list) else None


def save_disk_races(races: list[dict[str, Any]]) -> None:
    _write_json(
        RACES_FILE,
        {"races": races, "fetched_at": _now().isoformat()},
    )


def load_disk_race_detail(
    race_id: str | None = None, *, race_number: int | None = None
) -> dict[str, Any] | None:
    RACE_DETAILS_DIR.mkdir(parents=True, exist_ok=True)
    if race_id:
        data = _read_json(RACE_DETAILS_DIR / f"{race_id}.json")
        if data:
            return data
    if race_number is not None:
        return _read_json(RACE_DETAILS_DIR / f"race_{race_number}.json")
    return None


def save_disk_race_detail(
    race_id: str, race_number: int | None, detail: dict[str, Any]
) -> None:
    RACE_DETAILS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {**detail, "fetched_at": _now().isoformat()}
    _write_json(RACE_DETAILS_DIR / f"{race_id}.json", payload)
    if race_number is not None:
        _write_json(RACE_DETAILS_DIR / f"race_{race_number}.json", payload)
