#!/usr/bin/env python3
"""Report ORO submit cooldown to the local dashboard after a failed `oro submit`."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

DEFAULT_BASE = "http://127.0.0.1:8000"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Send ORO cooldown seconds to the SN15 dashboard",
    )
    parser.add_argument("hotkey", help="Miner hotkey SS58 address")
    parser.add_argument(
        "--seconds",
        type=int,
        help="Remaining cooldown seconds (e.g. 32098)",
    )
    parser.add_argument(
        "--error",
        help='Error text or JSON, e.g. \'Error: Cooldown active. Please wait 32098 seconds\'',
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE,
        help=f"Dashboard base URL (default: {DEFAULT_BASE})",
    )
    args = parser.parse_args()

    body: dict = {"hotkey": args.hotkey.strip()}
    if args.seconds is not None:
        body["remaining_seconds"] = args.seconds
    elif args.error:
        text = args.error.strip()
        if text.startswith("{"):
            try:
                body["error_json"] = json.loads(text)
            except json.JSONDecodeError:
                body["error_message"] = text
        else:
            body["error_message"] = text
    else:
        parser.error("Provide --seconds or --error")

    url = args.base_url.rstrip("/") + "/api/my-miners/report-cooldown"
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            out = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(detail, file=sys.stderr)
        return 1

    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
