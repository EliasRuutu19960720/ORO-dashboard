"""Persist and parse ORO submit cooldown (authoritative server times)."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_COOLDOWN_DISK = Path(__file__).resolve().parent.parent / ".cache" / "miner_cooldowns.json"
_COOLDOWN_SECONDS_RE = re.compile(
    r"(?:wait|retry(?:\s+after)?)\s*(?:in\s*)?(\d+)\s*seconds?",
    re.IGNORECASE,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_cooldown_remaining_seconds(
    *,
    text: str | None = None,
    payload: dict[str, Any] | None = None,
) -> int | None:
    """Parse seconds from ORO CooldownActiveError JSON or CLI text."""
    if payload:
        for key in (
            "remaining_seconds",
            "seconds_remaining",
            "cooldown_remaining_seconds",
        ):
            raw = payload.get(key)
            if raw is not None:
                try:
                    sec = int(raw)
                    if sec >= 0:
                        return sec
                except (TypeError, ValueError):
                    pass
        detail = payload.get("detail")
        if isinstance(detail, dict):
            return parse_cooldown_remaining_seconds(payload=detail)
        if isinstance(detail, str):
            return parse_cooldown_remaining_seconds(text=detail)

    if not text:
        return None

    stripped = text.strip()
    if not stripped:
        return None

    if stripped.startswith("{"):
        try:
            data = json.loads(stripped)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            parsed = parse_cooldown_remaining_seconds(payload=data)
            if parsed is not None:
                return parsed

    match = _COOLDOWN_SECONDS_RE.search(stripped)
    if match:
        return int(match.group(1))
    return None


def _normalize_record(raw: dict[str, Any]) -> dict[str, Any]:
    rec: dict[str, Any] = {}
    if "can_submit" in raw:
        rec["can_submit"] = bool(raw["can_submit"])
    if raw.get("next_allowed_at"):
        rec["next_allowed_at"] = str(raw["next_allowed_at"])
    if raw.get("last_submit_at"):
        rec["last_submit_at"] = str(raw["last_submit_at"])
    if raw.get("source"):
        rec["source"] = str(raw["source"])
    if raw.get("updated_at") is not None:
        rec["updated_at"] = float(raw["updated_at"])
    return rec


def load_cooldown_disk() -> dict[str, dict[str, Any]]:
    if not _COOLDOWN_DISK.exists():
        return {}
    try:
        payload = json.loads(_COOLDOWN_DISK.read_text(encoding="utf-8"))
        by_hotkey = payload.get("by_hotkey") or {}
        if not isinstance(by_hotkey, dict):
            return {}
        out: dict[str, dict[str, Any]] = {}
        for hk, rec in by_hotkey.items():
            if isinstance(rec, dict):
                out[str(hk).lower()] = _normalize_record(rec)
        return out
    except (OSError, json.JSONDecodeError, TypeError):
        return {}


def save_cooldown_disk(by_hotkey: dict[str, dict[str, Any]]) -> None:
    try:
        _COOLDOWN_DISK.parent.mkdir(parents=True, exist_ok=True)
        _COOLDOWN_DISK.write_text(
            json.dumps(
                {"by_hotkey": by_hotkey, "saved_at": time.time()},
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
    except OSError:
        pass


def _parse_iso_ms(iso: str | None) -> float | None:
    if not iso:
        return None
    text = str(iso).strip()
    if not text:
        return None
    if not (text.endswith("Z") or "+" in text[10:]):
        text = f"{text}Z"
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def cooldown_record_active(rec: dict[str, Any], *, now: float | None = None) -> bool:
    """True if stored cooldown still blocks submit or carries a future end time."""
    if not rec:
        return False
    now_ts = now if now is not None else time.time()
    updated = rec.get("updated_at")
    if updated is not None and now_ts - float(updated) > 7 * 24 * 3600:
        return False

    if rec.get("can_submit") is True:
        return True

    ends_ms = _parse_iso_ms(rec.get("next_allowed_at"))
    if ends_ms is not None and ends_ms > now_ts:
        return True

    if rec.get("can_submit") is False and ends_ms is None:
        return True

    return False


def apply_cooldown_record(miner: dict[str, Any], rec: dict[str, Any]) -> None:
    if "can_submit" in rec:
        miner["can_submit"] = rec["can_submit"]
    elif rec.get("next_allowed_at"):
        miner["can_submit"] = False
    next_allowed = rec.get("next_allowed_at")
    if next_allowed:
        miner["next_allowed_at"] = next_allowed
    else:
        miner.pop("next_allowed_at", None)
    if rec.get("last_submit_at"):
        miner["last_submit_at"] = rec["last_submit_at"]
    if rec.get("source"):
        miner["cooldown_source"] = rec["source"]


def persist_cooldown_record(
    hotkey: str,
    fields: dict[str, Any],
    *,
    source: str,
) -> dict[str, Any]:
    hk = (hotkey or "").lower()
    if not hk:
        return {}

    records = load_cooldown_disk()
    rec = _normalize_record(fields)
    rec["source"] = source
    rec["updated_at"] = time.time()
    records[hk] = rec
    save_cooldown_disk(records)
    return rec


def record_cooldown_from_error(
    hotkey: str,
    *,
    remaining_seconds: int | None = None,
    error_message: str | None = None,
    error_json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    seconds = remaining_seconds
    if seconds is None and error_json:
        seconds = parse_cooldown_remaining_seconds(payload=error_json)
    if seconds is None and error_message:
        seconds = parse_cooldown_remaining_seconds(text=error_message)

    if seconds is None or seconds < 0:
        raise ValueError(
            "Could not parse cooldown seconds from error (expected remaining_seconds or "
            "'Please wait N seconds')"
        )

    next_allowed = _utc_now() + timedelta(seconds=seconds)
    fields = {
        "can_submit": False,
        "next_allowed_at": next_allowed.isoformat(),
    }
    return persist_cooldown_record(hotkey, fields, source="submit_error")


def get_cooldown_record(hotkey: str) -> dict[str, Any] | None:
    hk = (hotkey or "").lower()
    if not hk:
        return None
    rec = load_cooldown_disk().get(hk)
    if rec and cooldown_record_active(rec):
        return rec
    return None
