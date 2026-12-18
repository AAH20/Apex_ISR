"""Validate Apex ISR SGP4 propagation against Vallado AIAA 2006-6753 vectors.

Downloads or accepts two reference files:

* ``SGP4-VER.TLE``  — verification TLEs (with screen-period columns appended)
* ``tcppver.out``   — expected TEME states for each test case

Both are distributed with the MIT-licensed python-sgp4 project and by CelesTrak:
https://celestrak.org/publications/AIAA/2006-6753/

Usage::

    python scripts/validate_vallado.py SGP4-VER.TLE tcppver.out
    python scripts/validate_vallado.py SGP4-VER.TLE tcppver.out --json report.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fusion.sgp4 import SGP4Error, SGP4Propagator, TLEParser

try:
    import sgp4.api as sgp4_api
except ImportError:  # pragma: no cover
    sgp4_api = None


def load_tles(path: Path) -> dict[int, tuple[str, str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    tles: dict[int, tuple[str, str]] = {}
    index = 0
    while index < len(lines) - 1:
        if lines[index].startswith("1 ") and lines[index + 1].startswith("2 "):
            satellite = int(lines[index][2:7])
            tles.setdefault(satellite, (lines[index][:69], lines[index + 1][:69]))
            index += 2
        else:
            index += 1
    return tles


def load_reference(path: Path) -> list[dict]:
    blocks: list[dict] = []
    current: dict | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if line.endswith(" xx"):
            current = {"sat": int(line.split()[0]), "rows": []}
            blocks.append(current)
            continue
        if current is None or not line.strip():
            continue
        current["rows"].append([float(value) for value in line.split()[:7]])
    return blocks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tle_file", type=Path)
    parser.add_argument("reference_file", type=Path)
    parser.add_argument("--json", type=Path, default=None, help="Write a JSON report")
    args = parser.parse_args()

    tles = load_tles(args.tle_file)
    blocks = load_reference(args.reference_file)

    cases = 0
    states_compared = 0
    expected_error_states = 0
    max_position_error = 0.0
    max_velocity_error = 0.0
    mismatches: list[str] = []
    failures: list[str] = []
    known_bad_checksum: list[int] = []

    for block in blocks:
        satellite = block["sat"]
        if satellite not in tles:
            failures.append(f"sat {satellite}: missing TLE")
            continue
        line1, line2 = tles[satellite]
        try:
            propagator = SGP4Propagator(TLEParser.parse(line1, line2))
        except SGP4Error as exc:
            # Vallado's SGP4-VER.TLE intentionally ships three bad-checksum
            # cases (33333/33334/33335) to exercise parser error handling.
            if satellite in (33333, 33334, 33335):
                known_bad_checksum.append(satellite)
            else:
                failures.append(f"sat {satellite}: propagator init failed: {exc}")
            continue
        cases += 1

        reference_engine = None
        if sgp4_api is not None:
            try:
                reference_engine = sgp4_api.Satrec.twoline2rv(line1, line2)
            except Exception:  # noqa: BLE001 - malformed reference TLE degrades to no error filter
                reference_engine = None

        for row in block["rows"]:
            tsince, x, y, z, vx, vy, vz = row
            expected_error = 0
            if reference_engine is not None:
                expected_error, _r, _v = reference_engine.sgp4_tsince(tsince)
            if expected_error != 0:
                expected_error_states += 1
                continue
            try:
                position, velocity = propagator.propagate(tsince)
            except SGP4Error as exc:
                mismatches.append(f"sat {satellite} t={tsince}: unexpected error: {exc}")
                continue
            position_error = max(abs(a - b) for a, b in zip(position, (x, y, z)))
            velocity_error = max(abs(a - b) for a, b in zip(velocity, (vx, vy, vz)))
            max_position_error = max(max_position_error, position_error)
            max_velocity_error = max(max_velocity_error, velocity_error)
            states_compared += 1

    report = {
        "cases": cases,
        "blocks": len(blocks),
        "states_compared": states_compared,
        "expected_error_states": expected_error_states,
        "known_bad_checksum_cases": known_bad_checksum,
        "max_position_error_km": max_position_error,
        "max_velocity_error_km_s": max_velocity_error,
        "mismatches": mismatches,
        "failures": failures,
    }
    print(json.dumps(report, indent=2))
    if args.json is not None:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    ok = not mismatches and not failures and states_compared > 0
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
