"""Resolve SN15 UID and on-chain identity name from Finney RPC."""

from __future__ import annotations

import asyncio
import json
from hashlib import blake2b
from pathlib import Path
from typing import Any

import httpx
import xxhash
from scalecodec.utils.ss58 import ss58_decode, ss58_encode

FINNEY_RPC = "https://entrypoint-finney.opentensor.ai:443"
NETUID = 15
CACHE_FILE = Path(__file__).resolve().parent.parent / ".cache" / "hotkey_chain.json"
NEURONS_CACHE_FILE = Path(__file__).resolve().parent.parent / ".cache" / "sn15_neurons_lite.bin"
CACHE_TTL_SEC = 300
NEURONS_BLOB_TTL_SEC = 120

_neurons_lock = asyncio.Lock()


def _twox128(text: str) -> bytes:
    return xxhash.xxh128(text.encode()).digest()


def _blake2_128_concat(data: bytes) -> bytes:
    digest = blake2b(data, digest_size=16).digest()
    return digest + data


def _decode_compact(data: bytes, offset: int = 0) -> tuple[int, int]:
    first = data[offset]
    mode = first & 0b11
    if mode == 0:
        return first >> 2, offset + 1
    if mode == 1:
        return (first >> 2) + (data[offset + 1] << 6), offset + 2
    if mode == 2:
        return (
            (first >> 2)
            + (data[offset + 1] << 6)
            + (data[offset + 2] << 14)
            + (data[offset + 3] << 22),
            offset + 4,
        )
    raise ValueError("compact integer too large")


def _account_bytes(ss58: str) -> bytes:
    decoded = ss58_decode(ss58, valid_ss58_format=42)
    if isinstance(decoded, bytes):
        return decoded
    if isinstance(decoded, str):
        h = decoded[2:] if decoded.startswith("0x") else decoded
        return bytes.fromhex(h)
    return bytes(decoded)


def _identity_v2_storage_key(coldkey: bytes) -> str:
    key = (
        _twox128("SubtensorModule")
        + _twox128("IdentitiesV2")
        + _blake2_128_concat(coldkey)
    )
    return "0x" + key.hex()


def _decode_identity_name(scale_hex: str | None) -> str | None:
    if not scale_hex or scale_hex in ("0x", "0x00"):
        return None
    raw = bytes.fromhex(scale_hex[2:] if scale_hex.startswith("0x") else scale_hex)
    if not raw or raw[0] == 0:
        return None
    data = raw[1:]
    idx = 0
    while idx < len(data):
        first = data[idx]
        if first >= 4:
            ln = first >> 2
            start = idx + 1
            end = start + ln
            if end <= len(data):
                try:
                    text = data[start:end].decode("utf-8")
                    if text and all(c.isprintable() for c in text):
                        return text
                except UnicodeDecodeError:
                    pass
        idx += 1
    return None


def _find_neuron(blob: bytes, hotkey: str) -> tuple[int, bytes] | None:
    """Return (uid, coldkey_bytes) for a hotkey on SN15, or None."""
    hk_b = _account_bytes(hotkey)
    start = 0
    while True:
        idx = blob.find(hk_b, start)
        if idx < 0:
            return None
        if idx + 64 <= len(blob):
            try:
                uid, pos = _decode_compact(blob, idx + 64)
                netuid, _ = _decode_compact(blob, pos)
                if netuid == NETUID:
                    return uid, blob[idx + 32 : idx + 64]
            except (IndexError, ValueError):
                pass
        start = idx + 1


async def _rpc_storage(client: httpx.AsyncClient, key: str) -> str | None:
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "state_getStorage",
        "params": [key],
    }
    res = await client.post(FINNEY_RPC, json=payload)
    res.raise_for_status()
    return res.json().get("result")


async def _fetch_neurons_blob(client: httpx.AsyncClient) -> bytes:
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "neuronInfo_getNeuronsLite",
        "params": [NETUID],
    }
    res = await client.post(FINNEY_RPC, json=payload)
    res.raise_for_status()
    data = res.json().get("result")
    if not data:
        raise RuntimeError("neuronInfo_getNeuronsLite returned empty data")
    return bytes(data)


async def get_subnet_hotkey_count() -> int:
    """Registered hotkeys (neurons) on SN15."""
    blob = await _get_neurons_blob()
    count, _ = _decode_compact(blob, 0)
    return count


async def refresh_neurons_blob() -> None:
    """Force-refresh SN15 neurons lite blob (used by background poll)."""
    async with _neurons_lock:
        async with httpx.AsyncClient(timeout=120.0) as client:
            blob = await _fetch_neurons_blob(client)
        NEURONS_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        NEURONS_CACHE_FILE.write_bytes(blob)


async def _get_neurons_blob() -> bytes:
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).timestamp()
    if NEURONS_CACHE_FILE.exists():
        age = now - NEURONS_CACHE_FILE.stat().st_mtime
        if age < NEURONS_BLOB_TTL_SEC:
            return NEURONS_CACHE_FILE.read_bytes()

    async with _neurons_lock:
        if NEURONS_CACHE_FILE.exists():
            age = now - NEURONS_CACHE_FILE.stat().st_mtime
            if age < NEURONS_BLOB_TTL_SEC:
                return NEURONS_CACHE_FILE.read_bytes()

        async with httpx.AsyncClient(timeout=120.0) as client:
            blob = await _fetch_neurons_blob(client)
        NEURONS_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        NEURONS_CACHE_FILE.write_bytes(blob)
        return blob


async def lookup_hotkey(
    hotkey: str,
    *,
    blob: bytes | None = None,
    fetch_identity: bool = True,
) -> dict[str, Any]:
    if blob is None:
        blob = await _get_neurons_blob()

    found = _find_neuron(blob, hotkey)
    if not found:
        return {
            "hotkey": hotkey,
            "uid": None,
            "chain_name": None,
            "subnet_registered": False,
        }

    uid, coldkey = found
    chain_name = None
    if fetch_identity:
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                id_hex = await _rpc_storage(client, _identity_v2_storage_key(coldkey))
            chain_name = _decode_identity_name(id_hex)
        except Exception:
            pass

    return {
        "hotkey": hotkey,
        "uid": uid,
        "chain_name": chain_name,
        "coldkey": ss58_encode(coldkey, ss58_format=42),
        "subnet_registered": True,
    }


async def lookup_hotkeys(
    hotkeys: list[str], *, fetch_identity: bool = True
) -> dict[str, dict[str, Any]]:
    blob = await _get_neurons_blob()
    sem = asyncio.Semaphore(8)

    async def one(hk: str) -> tuple[str, dict[str, Any]]:
        async with sem:
            try:
                return hk.lower(), await lookup_hotkey(
                    hk, blob=blob, fetch_identity=fetch_identity
                )
            except Exception as exc:
                return hk.lower(), {
                    "hotkey": hk,
                    "uid": None,
                    "chain_name": None,
                    "subnet_registered": None,
                    "error": str(exc),
                }

    pairs = await asyncio.gather(*(one(h) for h in hotkeys if h.strip()))
    return dict(pairs)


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


def _normalize_chain_entry(entry: dict[str, Any]) -> dict[str, Any]:
    if "subnet_registered" not in entry:
        entry["subnet_registered"] = entry.get("uid") is not None
    return entry


async def get_chain_info(
    hotkeys: list[str], *, fetch_identity: bool = False
) -> dict[str, dict[str, Any]]:
    """Cached UID + optional on-chain identity name per hotkey."""
    from datetime import datetime, timezone

    cache = _load_cache()
    now = datetime.now(timezone.utc).timestamp()
    out: dict[str, dict[str, Any]] = {}
    missing: list[str] = []

    for hk in hotkeys:
        key = hk.lower()
        cached = cache.get(key)
        if cached and now - cached.get("_ts", 0) < CACHE_TTL_SEC:
            out[key] = _normalize_chain_entry(
                {k: v for k, v in cached.items() if not k.startswith("_")}
            )
        else:
            missing.append(hk)

    if missing:
        fresh = await lookup_hotkeys(missing, fetch_identity=fetch_identity)
        for key, info in fresh.items():
            info = _normalize_chain_entry(info)
            prev = cache.get(key) or {}
            if info.get("uid") is None and prev.get("uid") is not None:
                info["last_uid"] = prev.get("last_uid") or prev.get("uid")
            elif info.get("uid") is not None:
                info["last_uid"] = info["uid"]
            elif prev.get("last_uid") is not None:
                info["last_uid"] = prev["last_uid"]
            cache[key] = {**info, "_ts": now}
            out[key] = info
        _save_cache(cache)

    return {k: _normalize_chain_entry(v) for k, v in out.items()}
