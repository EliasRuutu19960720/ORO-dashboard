"""SN15 metrics: alpha price from taostats.io, registration cost from taomarketcap.com."""

from __future__ import annotations

import os
import re
from typing import Any

import httpx

from app.taomarketcap_client import fetch_sn15_registration_cost

TAOSTATS_PAGE = "https://taostats.io/subnets/15/registration"
TAOSTATS_API = "https://api.taostats.io"
NETUID = 15
RAO = 1_000_000_000
USER_AGENT = "SN15-ORO-Dashboard/1.0 (metrics)"


def _rao_to_tao(rao: str | int | float) -> float:
    return int(rao) / RAO


def _fmt_tao(value: float, *, places: int = 4) -> str:
    text = f"{value:.{places}f}".rstrip("0").rstrip(".")
    return text or "0"


async def _fetch_page_html(client: httpx.AsyncClient) -> str:
    response = await client.get(
        TAOSTATS_PAGE,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
    )
    response.raise_for_status()
    return response.text


def _parse_alpha_price(html: str) -> float | None:
    """Alpha price (TAO) from embedded dTAO pool payload for netuid 15."""
    pos = 0
    while True:
        idx = html.find('\\"netuid\\":15', pos)
        if idx < 0:
            break
        segment = html[idx : idx + 900]
        match = re.search(r'\\"price\\":\\"([0-9.eE+-]+)\\"', segment)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass
        pos = idx + 8

    title = re.search(r"([0-9]+\.[0-9]+)\s*·\s*SN15", html)
    if title:
        try:
            return float(title.group(1))
        except ValueError:
            pass
    return None


def _parse_tao_usd_price(html: str) -> float | None:
    """TAO/USD from taostats header (e.g. $259.67)."""
    for match in re.finditer(r'\\"price\\":\\"([0-9.]+)\\"', html):
        try:
            value = float(match.group(1))
        except ValueError:
            continue
        if value > 1:
            return value
    return None


def _parse_sn15_registration_cost_tao(html: str) -> float | None:
    """SN15 neuron registration cost from taostats subnet payload."""
    pos = 0
    while True:
        idx = html.find('\\"netuid\\":15', pos)
        if idx < 0:
            break
        segment = html[idx : idx + 4000]
        match = re.search(r'\\"neuron_registration_cost\\":\\"([0-9]+)\\"', segment)
        if match:
            tao = _rao_to_tao(match.group(1))
            if 0.0001 < tao < 10:
                return tao
        pos = idx + 8
    return None


def _parse_registration_cost_tao(html: str) -> float | None:
    """Current SN15 registration cost on taostats."""
    return _parse_sn15_registration_cost_tao(html)


async def _fetch_via_api(
    client: httpx.AsyncClient, api_key: str
) -> dict[str, Any] | None:
    headers = {
        "Authorization": api_key,
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    alpha: float | None = None
    registration_tao: float | None = None

    try:
        pool = await client.get(
            f"{TAOSTATS_API}/api/dtao/pool/latest/v1",
            params={"netuid": NETUID},
            headers=headers,
        )
        if pool.status_code == 200:
            rows = pool.json().get("data") or []
            if rows:
                price = rows[0].get("price")
                if price is not None:
                    alpha = float(price)
    except Exception:
        pass

    try:
        reg = await client.get(
            f"{TAOSTATS_API}/api/subnet/registration_cost/latest/v1",
            params={"netuid": NETUID},
            headers=headers,
        )
        if reg.status_code == 200:
            rows = reg.json().get("data") or []
            if rows and rows[0].get("registration_cost") is not None:
                registration_tao = _rao_to_tao(rows[0]["registration_cost"])
    except Exception:
        pass

    if alpha is None and registration_tao is None:
        return None
    return {
        "alpha_price_tao": alpha,
        "registration_cost_tao": registration_tao,
        "source": "taostats_api",
    }


async def _merge_taomarketcap_registration(out: dict[str, Any]) -> None:
    """Registration cost always comes from TaoMarketCap (not taostats)."""
    try:
        tmc = await fetch_sn15_registration_cost()
    except Exception as exc:
        raise RuntimeError(f"TaoMarketCap registration cost: {exc}") from exc
    out["registration_cost_rao"] = tmc["registration_cost_rao"]
    out["registration_cost_tao"] = tmc["registration_cost_tao"]
    out["registration_cost"] = tmc["registration_cost"]
    out["registration_page_url"] = tmc["registration_page_url"]
    out["registration_source"] = tmc["source"]


async def fetch_taostats_nav_alpha_tao() -> dict[str, Any]:
    """
    Scrape taostats for TAO/USD and alpha only (fast navbar refresh).
    Registration cost comes from TaoMarketCap separately.
    """
    api_key = (os.environ.get("TAOSTATS_API_KEY") or "").strip()
    if api_key:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(12.0, connect=5.0),
            follow_redirects=True,
        ) as client:
            api_data = await _fetch_via_api(client, api_key)
            if api_data and api_data.get("alpha_price_tao") is not None:
                out: dict[str, Any] = {
                    "netuid": NETUID,
                    "source": "taostats_api",
                    "alpha_page_url": TAOSTATS_PAGE,
                    "tao_page_url": "https://taostats.io/",
                    "alpha_price_tao": api_data["alpha_price_tao"],
                    "alpha_price": _fmt_tao(api_data["alpha_price_tao"]),
                }
                if api_data.get("registration_cost_tao") is not None:
                    # Prefer TaoMarketCap for reg cost; API value kept for debug only.
                    pass
                return out

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(12.0, connect=5.0),
        follow_redirects=True,
    ) as client:
        html = await _fetch_page_html(client)

    tao_usd = _parse_tao_usd_price(html)
    alpha = _parse_alpha_price(html)

    if tao_usd is None and alpha is None:
        raise RuntimeError("Could not parse TAO/USD or alpha from taostats")

    out = {
        "netuid": NETUID,
        "source": "taostats_scrape",
        "alpha_page_url": TAOSTATS_PAGE,
        "tao_page_url": "https://taostats.io/",
    }
    if tao_usd is not None:
        out["tao_price_usd"] = tao_usd
        out["tao_price"] = f"${tao_usd:,.2f}"
    if alpha is not None:
        out["alpha_price_tao"] = alpha
        out["alpha_price"] = _fmt_tao(alpha)
    return out


async def fetch_taostats_live_nav_metrics() -> dict[str, Any]:
    """TAO/USD + alpha (taostats) and reg cost (TaoMarketCap). Prefer split refresh in main."""
    out = await fetch_taostats_nav_alpha_tao()
    await _merge_taomarketcap_registration(out)
    return out


async def fetch_sn15_taostats_metrics() -> dict[str, Any]:
    """
    Return live SN15 alpha price (taostats) and registration cost (TaoMarketCap).
    Uses taostats API when TAOSTATS_API_KEY is set, otherwise scrapes the public page.
    """
    api_key = (os.environ.get("TAOSTATS_API_KEY") or "").strip()
    errors: list[str] = []

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(20.0, connect=8.0),
        follow_redirects=True,
    ) as client:
        if api_key:
            try:
                api_data = await _fetch_via_api(client, api_key)
                if api_data and api_data.get("alpha_price_tao") is not None:
                    api_data.pop("registration_cost_tao", None)
                    api_data.pop("registration_cost", None)
                    if api_data.get("alpha_price_tao") is not None:
                        api_data["alpha_price"] = _fmt_tao(api_data["alpha_price_tao"])
                    api_data["netuid"] = NETUID
                    api_data["alpha_page_url"] = TAOSTATS_PAGE
                    api_data["source"] = "taostats_api"
                    await _merge_taomarketcap_registration(api_data)
                    return api_data
            except Exception as exc:
                errors.append(f"api: {exc}")

        try:
            html = await _fetch_page_html(client)
        except Exception as exc:
            raise RuntimeError(f"Could not load taostats page: {exc}") from exc

    alpha = _parse_alpha_price(html)

    if alpha is None:
        msg = "Could not parse SN15 alpha price from taostats"
        if errors:
            msg += f" ({'; '.join(errors)})"
        raise RuntimeError(msg)

    out: dict[str, Any] = {
        "netuid": NETUID,
        "source": "taostats_scrape",
        "alpha_page_url": TAOSTATS_PAGE,
        "alpha_price_tao": alpha,
        "alpha_price": _fmt_tao(alpha),
    }
    if errors:
        out["warnings"] = errors
    await _merge_taomarketcap_registration(out)
    return out
