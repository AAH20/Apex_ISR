#!/usr/bin/env python3
"""Probe the keyless endpoints listed in ``docs/free-data-sources.json``.

The catalog records documented source metadata; this script turns the subset
of keyless probe URLs into dated evidence of reachability and response shape.
It never sends API keys or touches authenticated endpoints.

Usage::

    python scripts/probe_free_sources.py
    python scripts/probe_free_sources.py --only celestrak-gp adsb-lol --timeout 15
"""

from __future__ import annotations

import argparse
import gzip
import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = ROOT / "docs" / "free-data-sources.json"
DEFAULT_OUTPUT = ROOT / "docs" / "free-data-sources-probe.json"
USER_AGENT = "ApexISR-source-probe/1.0 (research; contact: aah@a2zsoc.com)"
MAX_BYTES = 64 * 1024


def utc_now() -> str:
    """Return the current UTC instant as an ISO-8601 ``Z`` string."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def probe_source(source: dict[str, Any], timeout: float) -> dict[str, Any]:
    """Probe one catalog entry's keyless endpoint and return the observation."""
    url = str(source.get("probe_url") or "")
    method = str(source.get("probe_method") or "GET").upper()
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    extra_headers = source.get("probe_headers")
    if isinstance(extra_headers, dict):
        headers.update({str(k): str(v) for k, v in extra_headers.items()})

    request = urllib.request.Request(url, headers=headers, method=method)
    started = time.perf_counter()
    result: dict[str, Any] = {"url": url, "method": method}
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_BYTES)
            if response.headers.get("Content-Encoding", "").lower() == "gzip":
                try:
                    raw = gzip.decompress(raw)
                except (EOFError, OSError):
                    # A truncated gzip stream (read cap) is fine for a reachability probe.
                    raw = b""
            text = raw.decode("utf-8", "replace").replace("\n", " ").strip()
            result.update(
                {
                    "ok": True,
                    "http_status": response.status,
                    "content_type": response.headers.get("Content-Type", ""),
                    "bytes_read": len(raw),
                    "ms": round((time.perf_counter() - started) * 1000),
                    "sample": text[:160],
                }
            )
    except urllib.error.HTTPError as error:
        try:
            detail = error.read(256).decode("utf-8", "replace").replace("\n", " ").strip()
        except OSError:
            detail = ""
        result.update(
            {
                "ok": False,
                "http_status": error.code,
                "error": f"HTTP {error.code} {error.reason}",
                "ms": round((time.perf_counter() - started) * 1000),
                "sample": detail[:160],
            }
        )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        result.update(
            {
                "ok": False,
                "http_status": 0,
                "error": f"{type(error).__name__}: {error}",
                "ms": round((time.perf_counter() - started) * 1000),
            }
        )
    return result


def main() -> int:
    """Probe every selected source, write a report, and print a summary."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG, help="Input catalog JSON")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output probe report JSON")
    parser.add_argument("--timeout", type=float, default=20.0, help="Per-request timeout in seconds")
    parser.add_argument("--workers", type=int, default=12, help="Concurrent probe workers")
    parser.add_argument("--only", nargs="*", default=None, help="Optional source ids to probe")
    args = parser.parse_args()

    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    selected = [
        source
        for source in catalog.get("sources", [])
        if source.get("probe_url") and (not args.only or source["id"] in args.only)
    ]

    def run(source: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        return str(source["id"]), probe_source(source, args.timeout)

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        pairs = list(pool.map(run, selected))
    results = dict(pairs)
    passed = sum(1 for item in results.values() if item.get("http_status") == 200)
    report = {
        "checked_at": utc_now(),
        "catalog_generated_at": catalog.get("generated_at"),
        "total": len(results),
        "http_200": passed,
        "results": results,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for source_id, item in results.items():
        status = item.get("http_status", 0)
        line = f"{status:>3}  {item.get('ms', 0):>6}ms  {source_id:<28} {item.get('error') or item.get('url', '')}"
        print(line)
    print(f"\n{passed}/{len(results)} returned HTTP 200; report written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
