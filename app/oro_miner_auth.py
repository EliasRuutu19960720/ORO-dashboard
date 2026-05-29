"""Sign ORO miner API requests using local hotkey wallet files."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

import sr25519

from app.hotkey_registry import hotkeys_dir

_WALLET_BY_SS58: dict[str, Path] | None = None
_WALLET_INDEX_AT = 0.0
_WALLET_INDEX_TTL = 60.0


def _index_wallets() -> dict[str, Path]:
    global _WALLET_BY_SS58, _WALLET_INDEX_AT
    now = time.time()
    if _WALLET_BY_SS58 is not None and now - _WALLET_INDEX_AT < _WALLET_INDEX_TTL:
        return _WALLET_BY_SS58

    by_ss58: dict[str, Path] = {}
    directory = hotkeys_dir()
    if directory.is_dir():
        for path in sorted(directory.iterdir()):
            if not path.is_file():
                continue
            name = path.name
            if name.endswith("pub.txt") or name.endswith(".txt"):
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(data, dict):
                continue
            ss58 = data.get("ss58Address") or data.get("ss58_address")
            seed = data.get("secretSeed") or data.get("secret_seed")
            if not ss58 or not seed:
                continue
            by_ss58[str(ss58).lower()] = path

    _WALLET_BY_SS58 = by_ss58
    _WALLET_INDEX_AT = now
    return by_ss58


def wallet_path_for_hotkey(hotkey: str) -> Path | None:
    if not hotkey:
        return None
    return _index_wallets().get(hotkey.lower())


def load_keypair(hotkey: str) -> tuple[str, tuple[bytes, bytes]] | None:
    """Return (ss58_address, sr25519_keypair) for a hotkey with a local wallet file."""
    path = wallet_path_for_hotkey(hotkey)
    if not path:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    ss58 = data.get("ss58Address") or data.get("ss58_address")
    seed_raw = data.get("secretSeed") or data.get("secret_seed")
    if not ss58 or not seed_raw:
        return None
    seed_hex = str(seed_raw).removeprefix("0x")
    try:
        seed = bytes.fromhex(seed_hex)
    except ValueError:
        return None
    if len(seed) != 32:
        return None
    return str(ss58), sr25519.pair_from_seed(seed)


def build_auth_headers(hotkey: str, keypair: tuple[bytes, bytes]) -> dict[str, str]:
    timestamp = str(int(time.time()))
    nonce = str(uuid.uuid4())
    message = f"{hotkey}:{timestamp}:{nonce}".encode()
    signature = "0x" + bytes(sr25519.sign(keypair, message)).hex()
    return {
        "X-Hotkey": hotkey,
        "X-Timestamp": timestamp,
        "X-Nonce": nonce,
        "X-Signature": signature,
    }


def parse_miner_agents_response(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract cooldown + last submit from /v1/miner/agents."""
    submitted_times: list[str] = []
    for agent in payload.get("agents") or []:
        latest = agent.get("latest_version") or {}
        submitted = latest.get("submitted_at")
        if submitted:
            submitted_times.append(str(submitted))

    last_submit_at = max(submitted_times) if submitted_times else None
    out: dict[str, Any] = {
        "next_allowed_at": payload.get("next_allowed_at"),
        "last_submit_at": last_submit_at,
    }
    if "can_submit" in payload:
        out["can_submit"] = bool(payload.get("can_submit"))
    return out
