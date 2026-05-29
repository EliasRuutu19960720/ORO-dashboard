"""Load hotkey display names from local wallet files."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DEFAULT_HOTKEYS_DIR = Path(r"D:\W_info\Leona\hotkeys")

_registry_cache: dict[str, str] | None = None


def hotkeys_dir() -> Path:
    raw = os.environ.get("SN15_HOTKEYS_DIR", "").strip()
    return Path(raw) if raw else DEFAULT_HOTKEYS_DIR


def load_hotkey_registry(*, force: bool = False) -> dict[str, str]:
    """Map SS58 hotkey (lowercase) -> display name from wallet filenames."""
    global _registry_cache
    if _registry_cache is not None and not force:
        return _registry_cache

    names: dict[str, str] = {}
    directory = hotkeys_dir()
    if not directory.is_dir():
        _registry_cache = names
        return names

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
        if not ss58:
            continue
        names[str(ss58).lower()] = path.stem

    _registry_cache = names
    return names


def lookup_hotkey_name(hotkey: str, registry: dict[str, str] | None = None) -> str:
    if not hotkey:
        return ""
    reg = registry if registry is not None else load_hotkey_registry()
    return reg.get(hotkey.lower(), "")
