"""Command-line interface for Apex ISR.

Installed as the ``apex-isr`` console script (also runnable as
``python -m apex_isr``).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import __version__, service


def _read_source(value: str) -> str:
    """Return the contents of ``value`` if it is a file path, else ``value``."""
    path = Path(value)
    try:
        if path.is_file():
            return path.read_text(encoding="utf-8")
    except OSError:
        pass
    return value


def _extract_tles(text: str) -> list[tuple[str, str]]:
    """Extract (line1, line2) pairs from TLE text (2-line or 3-line sets)."""
    lines = [line.rstrip("\r") for line in text.splitlines()]
    pairs: list[tuple[str, str]] = []
    index = 0
    while index < len(lines) - 1:
        if lines[index].startswith("1 ") and lines[index + 1].startswith("2 "):
            pairs.append((lines[index], lines[index + 1]))
            index += 2
        else:
            index += 1
    return pairs


def _load_tles(value: str) -> list[tuple[str, str]]:
    pairs = _extract_tles(_read_source(value))
    if not pairs:
        raise SystemExit("No valid TLE pair found (expected lines starting with '1 ' and '2 ').")
    return pairs


def _parse_minutes(value: str) -> list[float]:
    try:
        return [float(part) for part in value.split(",") if part.strip()]
    except ValueError as exc:
        raise SystemExit(f"Invalid minutes list: {value!r}") from exc


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="apex-isr",
        description="Apex ISR command line: TLE parsing, SGP4 propagation and conjunction screening.",
    )
    parser.add_argument("--version", action="version", version=f"apex-isr {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve = subparsers.add_parser("serve", help="Run the HTTP API with uvicorn")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")

    subparsers.add_parser("mcp", help="Run the MCP stdio server")
    subparsers.add_parser("info", help="Print service capabilities as JSON")

    cot = subparsers.add_parser("cot", help="Encode a track as Cursor-on-Target (CoT) XML")
    cot.add_argument("--uid", required=True)
    cot.add_argument("--lat", type=float, required=True)
    cot.add_argument("--lon", type=float, required=True)
    cot.add_argument("--hae", type=float, default=0.0)
    cot.add_argument("--type", dest="cot_type", default="a-u-G")
    cot.add_argument("--callsign")
    cot.add_argument("--stale-seconds", type=float, default=120.0)
    cot.add_argument("--remarks")

    parse = subparsers.add_parser("parse", help="Parse a TLE and print JSON")
    parse.add_argument("tle", help="Path to a TLE file, or literal TLE lines separated by newlines")

    propagate = subparsers.add_parser("propagate", help="Propagate a TLE with SGP4/SDP4")
    propagate.add_argument("tle", help="Path to a TLE file, or literal TLE lines separated by newlines")
    propagate.add_argument(
        "--minutes",
        default="0",
        help="Comma-separated times since epoch in minutes (default: 0)",
    )

    screen = subparsers.add_parser("screen", help="Screen a TLE catalog pairwise for close approaches")
    screen.add_argument("tle", help="Path to a TLE catalog file, or literal TLE lines separated by newlines")
    screen.add_argument("--window-minutes", type=float, default=1440.0)
    screen.add_argument("--step-minutes", type=float, default=10.0)
    screen.add_argument("--threshold-km", type=float, default=10.0)
    screen.add_argument("--hard-body-radius", type=float, default=0.0)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point. Returns a process exit code."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "serve":
        try:
            import uvicorn
        except ImportError:
            print(
                "uvicorn is not installed. Install the API extras: pip install 'apex-isr[api]'",
                file=sys.stderr,
            )
            return 1
        uvicorn.run("apex_isr.api:app", host=args.host, port=args.port, reload=args.reload)
        return 0

    if args.command == "mcp":
        from .mcp_server import main as mcp_main

        mcp_main()
        return 0

    if args.command == "info":
        print(json.dumps(service.get_info(), indent=2))
        return 0

    if args.command == "cot":
        try:
            result = service.format_cot(
                args.uid,
                args.lat,
                args.lon,
                args.hae,
                cot_type=args.cot_type,
                callsign=args.callsign,
                stale_seconds=args.stale_seconds,
                remarks=args.remarks,
            )
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(result["cot_xml"])
        return 0

    if args.command in {"parse", "propagate", "screen"}:
        tles = _load_tles(args.tle)

    try:
        if args.command == "parse":
            line1, line2 = tles[0]
            result: dict[str, Any] = service.parse_tle(line1, line2)
        elif args.command == "propagate":
            line1, line2 = tles[0]
            result = service.propagate(line1, line2, _parse_minutes(args.minutes))
        elif args.command == "screen":
            result = service.screen_tles(
                [{"line1": line1, "line2": line2} for line1, line2 in tles],
                window_minutes=args.window_minutes,
                step_minutes=args.step_minutes,
                threshold_km=args.threshold_km,
                hard_body_radius=args.hard_body_radius,
            )
        else:  # pragma: no cover - argparse enforces the choices
            parser.error(f"unknown command: {args.command}")
            return 2
    except (ValueError, service.SGP4Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
