"""Scrape TaoStats coldkey account balance cards from the public account page."""

from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

TAOSTATS_ACCOUNT_BASE = "https://taostats.io/account"
DEFAULT_ACCOUNT_ADDRESS = "5FpctiJuen1Y12E79A8VU5w6wkZyTfRFoFoCMCdpmHietnw9"
RAO = 1_000_000_000
USER_AGENT = "SN15-ORO-Dashboard/1.0 (account)"


def default_account_address() -> str:
    return os.environ.get("TAOSTATS_ACCOUNT_ADDRESS", DEFAULT_ACCOUNT_ADDRESS).strip()


def _rao_to_tao(value: str | int | float | None) -> float:
    if value is None:
        return 0.0
    return int(value) / RAO


def _extract_account_object(html: str, address: str) -> dict[str, Any] | None:
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:\\.|[^"\\])*)"\]\)', html)
    needle = f'{{"address":{{"ss58":"{address}"'
    for chunk in chunks:
        text = chunk.encode("utf-8").decode("unicode_escape", errors="ignore")
        if address not in text or "balance_total" not in text:
            continue
        start = text.find(needle)
        if start < 0:
            continue
        depth = 0
        end = start
        for idx in range(start, len(text)):
            ch = text[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = idx + 1
                    break
        if end <= start:
            continue
        try:
            return json.loads(text[start:end])
        except json.JSONDecodeError:
            continue
    return None


def _fmt_tao(value: float, *, places: int = 9) -> str:
    text = f"{value:.{places}f}".rstrip("0").rstrip(".")
    return text or "0"


def _fmt_usd(value: float) -> str:
    return f"{value:,.2f}"


def _build_payload(raw: dict[str, Any], *, address: str, tao_usd: float | None) -> dict[str, Any]:
    total_tao = _rao_to_tao(raw.get("balance_total"))
    total_ago_tao = _rao_to_tao(raw.get("balance_total_24hr_ago"))
    change_tao = total_tao - total_ago_tao
    change_pct = (change_tao / total_ago_tao * 100.0) if total_ago_tao else 0.0

    root_tao = _rao_to_tao(raw.get("balance_staked_root"))
    free_tao = _rao_to_tao(raw.get("balance_free"))
    alpha_tao = _rao_to_tao(raw.get("balance_staked_alpha_as_tao"))
    liquidity_tao = _rao_to_tao(raw.get("balance_liquidity"))
    reserved_tao = _rao_to_tao(raw.get("balance_reserved"))
    delegated_tao = _rao_to_tao(raw.get("balance_staked"))

    total_usd = total_tao * tao_usd if tao_usd else None
    change_usd = change_tao * tao_usd if tao_usd else None
    delegated_usd = delegated_tao * tao_usd if tao_usd else None

    breakdown_total = root_tao + free_tao + alpha_tao + liquidity_tao + reserved_tao
    if breakdown_total <= 0:
        breakdown_total = total_tao or 1.0

    def pct(part: float) -> float:
        return max(0.0, min(100.0, (part / breakdown_total) * 100.0))

    return {
        "address": address,
        "account_url": f"{TAOSTATS_ACCOUNT_BASE}/{address}",
        "rank": raw.get("rank"),
        "block_number": raw.get("block_number"),
        "timestamp": raw.get("timestamp"),
        "balance_total_tao": total_tao,
        "balance_total": _fmt_tao(total_tao),
        "balance_total_usd": _fmt_usd(total_usd) if total_usd is not None else None,
        "change_24h_tao": change_tao,
        "change_24h": _fmt_tao(change_tao, places=2),
        "change_24h_usd": _fmt_usd(change_usd) if change_usd is not None else None,
        "change_24h_percent": round(change_pct, 2),
        "delegated_tao": delegated_tao,
        "delegated": _fmt_tao(delegated_tao, places=6),
        "delegated_usd": _fmt_usd(delegated_usd) if delegated_usd is not None else None,
        "breakdown": {
            "root_tao": root_tao,
            "root": _fmt_tao(root_tao, places=1),
            "free_tao": free_tao,
            "free": _fmt_tao(free_tao, places=6),
            "alpha_tao": alpha_tao,
            "alpha": _fmt_tao(alpha_tao, places=6),
            "liquidity_tao": liquidity_tao,
            "liquidity": _fmt_tao(liquidity_tao, places=1),
            "reserved_tao": reserved_tao,
            "reserved": _fmt_tao(reserved_tao, places=1),
        },
        "breakdown_pct": {
            "root": pct(root_tao),
            "free": pct(free_tao),
            "alpha": pct(alpha_tao),
            "liquidity": pct(liquidity_tao),
            "reserved": pct(reserved_tao),
        },
        "tao_usd": tao_usd,
        "source": "taostats_scrape",
    }


async def fetch_taostats_account_summary(
    address: str | None = None,
    *,
    tao_usd: float | None = None,
) -> dict[str, Any]:
    """Fetch Balance / Breakdown / 24h change for a TaoStats coldkey account page."""
    addr = (address or default_account_address()).strip()
    if len(addr) < 40:
        raise RuntimeError("Invalid TaoStats account address")

    async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
        response = await client.get(
            f"{TAOSTATS_ACCOUNT_BASE}/{addr}",
            headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
        )
        response.raise_for_status()
        html = response.text

    raw = _extract_account_object(html, addr)
    if not raw:
        raise RuntimeError("Could not parse account balance from TaoStats page")

    return _build_payload(raw, address=addr, tao_usd=tao_usd)
