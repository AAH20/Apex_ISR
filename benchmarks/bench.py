"""Benchmarks for Apex ISR core operations and service surfaces.

Usage::

    python benchmarks/bench.py                      # JSON to stdout
    python benchmarks/bench.py --json benchmarks/results.json
    python benchmarks/bench.py --markdown BENCHMARKS.md
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apex_isr import __version__, service
from fusion.sgp4 import SGP4Propagator, TLEParser
from fusion.track import TrackConfig, TrackManager

ISS = (
    "1 25544U 98067A   08264.51782528 -.00002182  00000-0 -11606-4 0  2927",
    "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.72125391563537",
)
MOLNIYA = (
    "1 24966U 97058A   08264.47108495  .00000018  00000-0  10000-3 0  9997",
    "2 24966  63.1706 107.5492 7159102 264.4486  10.0618  2.00612534105082",
)


def _vallado_tles(count: int = 8) -> list[tuple[str, str]]:
    """Return valid TLE pairs from the checked-in Vallado vector fixture."""
    data = json.loads((ROOT / "tests" / "data" / "vallado_vectors.json").read_text())
    return [(case["line1"], case["line2"]) for case in data["cases"][:count]]


def _measure_throughput(fn: Callable[[], int], repeats: int = 5) -> dict[str, Any]:
    samples: list[tuple[float, int]] = []
    for _ in range(repeats):
        start = time.perf_counter()
        operations = fn()
        elapsed = time.perf_counter() - start
        samples.append((elapsed, operations))
    samples.sort(key=lambda item: item[0])
    elapsed, operations = samples[len(samples) // 2]
    return {
        "kind": "throughput",
        "operations": operations,
        "median_seconds": elapsed,
        "per_second": operations / elapsed if elapsed > 0 else None,
    }


def _measure_latency(latencies_ms: list[float]) -> dict[str, Any]:
    ordered = sorted(latencies_ms)
    count = len(ordered)

    def _percentile(p: float) -> float:
        index = min(count - 1, max(0, round(p * (count - 1))))
        return ordered[index]

    return {
        "kind": "latency",
        "requests": count,
        "p50_ms": _percentile(0.50),
        "p95_ms": _percentile(0.95),
        "max_ms": ordered[-1],
    }


def _api_client():
    from fastapi.testclient import TestClient

    from apex_isr.api import app

    return TestClient(app)


def run_benchmarks() -> dict[str, Any]:
    """Run all benchmarks and return a results dict."""
    import sgp4 as sgp4_pkg

    iss_tle = TLEParser.parse(*ISS)
    iss_prop = SGP4Propagator(iss_tle)
    mol_tle = TLEParser.parse(*MOLNIYA)
    mol_prop = SGP4Propagator(mol_tle)

    state1 = {"position": [0.0, 0.0, 0.0], "velocity": [100.0, 0.0, 0.0], "object_id": "A"}
    state2 = {"position": [1000.0, 0.0, 0.0], "velocity": [-100.0, 0.0, 0.0], "object_id": "B"}

    track_payload = {
        "track_id": "TRK-1",
        "position": (10.0, 10.0),
        "velocity": (5.0, 0.0),
        "altitude": 100.0,
        "status": "confirmed",
        "hits": 6,
        "history": [],
    }
    context = {"asset_position": (0.0, 0.0), "asset_radius": 50.0}

    entities = [
        {
            "source": "osint" if index % 2 == 0 else "sigint",
            "entity_type": "person",
            "name": f"Person {index % 25}",
            "aliases": [],
            "attributes": {},
        }
        for index in range(100)
    ]

    catalog = [{"line1": line1, "line2": line2} for line1, line2 in _vallado_tles(8)]

    results: list[dict[str, Any]] = []

    def record(name: str, fn: Callable[[], int], repeats: int = 5) -> None:
        entry = _measure_throughput(fn, repeats=repeats)
        entry["name"] = name
        results.append(entry)

    def bench_tle_parse() -> int:
        for _ in range(2000):
            TLEParser.parse(*ISS)
        return 2000

    def bench_propagate_near() -> int:
        for index in range(20000):
            iss_prop.propagate(index % 1440)
        return 20000

    def bench_propagate_deep() -> int:
        for index in range(10000):
            mol_prop.propagate(index % 1440)
        return 10000

    def bench_conjunction() -> int:
        for _ in range(1000):
            service.conjunction_from_states(state1, state2, 5.0)
        return 1000

    def bench_screen() -> int:
        for _ in range(3):
            service.screen_tles(catalog, 1440.0, 10.0, 10.0)
        return 3

    def bench_threat() -> int:
        for _ in range(2000):
            service.assess_threat(track_payload, context)
        return 2000

    def bench_entities() -> int:
        for _ in range(50):
            service.resolve_entities(entities)
        return 50

    record("tle_parse", bench_tle_parse)
    record("sgp4_propagate_near", bench_propagate_near)
    record("sgp4_propagate_deep", bench_propagate_deep)
    record("conjunction_from_states", bench_conjunction, repeats=3)
    record("screen_8sat_24h", bench_screen, repeats=3)
    record("threat_assess", bench_threat, repeats=3)
    record("resolve_entities_100", bench_entities, repeats=3)

    def _track_ingest() -> int:
        manager = TrackManager(TrackConfig())
        for index in range(5000):
            manager.process_detection((float(index % 100), float(index % 37)), (0.0, 0.0), timestamp=float(index))
        return 5000

    record("track_process_detection", _track_ingest, repeats=3)

    # API latency via in-process TestClient
    client = _api_client()

    def _latency(path: str, method: str = "GET", payload: dict[str, Any] | None = None, count: int = 200) -> dict[str, Any]:
        latencies: list[float] = []
        for _ in range(count):
            start = time.perf_counter()
            if method == "GET":
                response = client.get(path)
            else:
                response = client.post(path, json=payload)
            latencies.append((time.perf_counter() - start) * 1000.0)
            if response.status_code != 200:
                raise RuntimeError(f"{method} {path} returned {response.status_code}")
        result = _measure_latency(latencies)
        result["path"] = path
        result["method"] = method
        return result

    health = _latency("/health")
    health["name"] = "api_health"
    results.append(health)

    propagate = _latency(
        "/v1/propagate",
        method="POST",
        payload={"line1": ISS[0], "line2": ISS[1], "tsince_minutes": [0.0, 10.0]},
        count=50,
    )
    propagate["name"] = "api_propagate"
    results.append(propagate)

    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "version": __version__,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor() or platform.machine(),
            "cpu_count": None,
            "numpy": np.__version__,
            "sgp4": getattr(sgp4_pkg, "__version__", "unknown"),
        },
        "results": results,
    }


def render_markdown(report: dict[str, Any]) -> str:
    env = report["environment"]
    lines = [
        "# Apex ISR Benchmarks",
        "",
        f"Generated: {report['generated_at']} · version {report['version']}",
        "",
        "## Environment",
        "",
        f"- Python {env['python']} on {env['platform']}",
        f"- numpy {env['numpy']} · sgp4 {env['sgp4']}",
        "",
        "## Results",
        "",
        "| Benchmark | Kind | Operations / requests | Median time | Throughput / latency |",
        "|---|---|---|---|---|",
    ]
    for entry in report["results"]:
        if entry["kind"] == "throughput":
            metric = f"{entry['per_second']:,.0f} ops/s"
            time_text = f"{entry['median_seconds'] * 1000:.1f} ms"
            ops = f"{entry['operations']:,}"
        else:
            metric = f"p50 {entry['p50_ms']:.2f} ms · p95 {entry['p95_ms']:.2f} ms"
            time_text = f"{entry['p50_ms']:.2f} ms p50"
            ops = f"{entry['requests']:,}"
        lines.append(f"| `{entry['name']}` | {entry['kind']} | {ops} | {time_text} | {metric} |")
    lines += [
        "",
        "## Method",
        "",
        "- Each throughput benchmark runs five repetitions (three for expensive cases) and reports the median.",
        "- Latency is measured in-process over the FastAPI `TestClient` (no network stack) at the stated request count.",
        "- `screen_8sat_24h` screens 8 catalogs of 8 satellites over 24 h at 10-minute steps (1,160 propagation samples/run).",
        "",
        "Reproduce with `python benchmarks/bench.py --markdown BENCHMARKS.md`.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Apex ISR benchmarks")
    parser.add_argument("--json", type=Path, default=None, help="Write JSON results")
    parser.add_argument("--markdown", type=Path, default=None, help="Write Markdown results")
    args = parser.parse_args()

    report = run_benchmarks()
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.markdown is not None:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(render_markdown(report), encoding="utf-8")
    if args.json is None and args.markdown is None:
        print(json.dumps(report, indent=2))
    else:
        print(render_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
