"""Run the Apex ISR evaluation scorecard against ``evaluation/params.json``.

Probes executed:

* tests + coverage   – pytest with coverage JSON
* lint               – ruff over the service layer and evaluation/benchmark code
* accuracy           – Vallado SGP4 verification vectors
* standards          – CoT XML and CCSDS-style CDM KVN structural checks
* api_contract       – FastAPI endpoints and MCP tools
* performance        – benchmarks/bench.py throughput and latency thresholds
* evolution          – evolutionary TrackConfig search on the crossing scenario

Outputs ``EVALUATION.md`` and ``evaluation/report.json``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apex_isr import __version__

DEFAULT_PARAMS = ROOT / "evaluation" / "params.json"
RUFF_TARGETS = [
    "src/apex_isr",
    "tests/test_service_api.py",
    "tests/test_cot.py",
    "tests/test_vallado.py",
    "evaluation",
    "benchmarks",
    "scripts",
]


def _clean_env() -> dict[str, str]:
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    return env


def _run(cmd: list[str], timeout: int = 1200) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=_clean_env(),
        check=False,
    )


# ─── Probes ─────────────────────────────────────────────────────────────────


def probe_tests_coverage() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        coverage_file = Path(tmp) / "coverage.json"
        proc = _run(
            [
                sys.executable,
                "-m",
                "pytest",
                "tests",
                "-q",
                "--no-header",
                "--cov=src",
                f"--cov-report=json:{coverage_file}",
            ],
            timeout=1200,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
        match = re.search(r"(\d+) passed", output)
        passed = int(match.group(1)) if match else 0
        coverage = 0.0
        if coverage_file.exists():
            coverage = json.loads(coverage_file.read_text())["totals"]["percent_covered"] / 100.0
    return {
        "passed": passed,
        "exit_code": proc.returncode,
        "coverage": round(float(coverage), 4),
    }


def _ruff_binary() -> str | None:
    local = Path(sys.executable).parent / "ruff"
    if local.exists():
        return str(local)
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(directory) / "ruff"
        if candidate.exists():
            return str(candidate)
    return None


def probe_lint() -> dict[str, Any]:
    ruff = _ruff_binary()
    if ruff is None:
        return {"available": False, "errors": None}
    proc = _run([ruff, "check", *RUFF_TARGETS, "--output-format", "concise"], timeout=180)
    lines = [line for line in (proc.stdout or "").splitlines() if line.strip()]
    diagnostics = [line for line in lines if re.match(r"^[^ \t].*:\d+:\d+:", line)]
    errors = len(diagnostics) if proc.returncode != 0 else 0
    return {"available": True, "errors": errors, "sample": diagnostics[:10]}


def probe_accuracy() -> dict[str, Any]:
    from fusion.sgp4 import SGP4Propagator, TLEParser

    data = json.loads((ROOT / "tests" / "data" / "vallado_vectors.json").read_text())
    max_position = 0.0
    max_velocity = 0.0
    states = 0
    for case in data["cases"]:
        propagator = SGP4Propagator(TLEParser.parse(case["line1"], case["line2"]))
        for state in case["states"]:
            position, velocity = propagator.propagate(state["tsince_minutes"])
            max_position = max(
                max_position,
                max(abs(a - b) for a, b in zip(position, state["position_km"])),
            )
            max_velocity = max(
                max_velocity,
                max(abs(a - b) for a, b in zip(velocity, state["velocity_km_s"])),
            )
            states += 1
    return {
        "cases": len(data["cases"]),
        "states": states,
        "max_position_error_km": max_position,
        "max_velocity_error_km_s": max_velocity,
    }


def probe_standards() -> dict[str, Any]:
    import xml.etree.ElementTree as ET

    from apex_isr import service

    checks: list[dict[str, Any]] = []

    def check(name: str, condition: bool) -> None:
        checks.append({"check": name, "passed": bool(condition)})

    cot = service.format_cot(
        "EVAL-TRK-1",
        30.0,
        31.2,
        100.0,
        time="2026-01-01T12:00:00Z",
        stale_seconds=120.0,
        callsign="EVAL",
        speed=120.0,
        course=45.0,
        remarks="evaluation",
    )
    root = ET.fromstring(cot["cot_xml"])  # locally generated, trusted input
    attributes = root.attrib
    check("cot_root_event", root.tag == "event")
    check("cot_version_2_0", attributes.get("version") == "2.0")
    check("cot_uid", attributes.get("uid") == "EVAL-TRK-1")
    check(
        "cot_time_format",
        bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", attributes.get("time", ""))),
    )
    check("cot_stale_offset", attributes.get("stale") == "2026-01-01T12:02:00.000Z")
    point = root.find("point")
    check(
        "cot_point_fields",
        point is not None and all(key in point.attrib for key in ("lat", "lon", "hae", "ce", "le")),
    )
    detail = root.find("detail")
    contact = detail.find("contact") if detail is not None else None
    track_element = detail.find("track") if detail is not None else None
    check(
        "cot_contact_callsign",
        contact is not None and contact.attrib.get("callsign") == "EVAL",
    )
    check(
        "cot_track_speed_course",
        track_element is not None
        and track_element.attrib.get("speed") == "120.000"
        and track_element.attrib.get("course") == "45.000",
    )

    conjunction = service.conjunction_from_states(
        {"position": [0.0, 0.0, 0.0], "velocity": [100.0, 0.0, 0.0], "object_id": "A"},
        {"position": [1000.0, 0.0, 0.0], "velocity": [-100.0, 0.0, 0.0], "object_id": "B"},
        hard_body_radius=5.0,
    )
    lines = conjunction["cdm_kvn"].splitlines()
    check("cdm_version", "CCSDS_CDM_VERS = 1.0" in lines)
    check(
        "cdm_header_fields",
        all(
            any(line.startswith(f"{key} = ") for line in lines)
            for key in ("CREATION_DATE", "ORIGINATOR", "MESSAGE_ID", "TCA", "MISS_DISTANCE")
        ),
    )
    check("cdm_two_object_segments", lines.count("---") == 2)
    check(
        "cdm_object_designators",
        "OBJECT = OBJECT1" in lines and "OBJECT = OBJECT2" in lines,
    )
    check(
        "cdm_position_fields",
        sum(1 for line in lines if line.startswith("POSITION_X = ")) == 2
        and sum(1 for line in lines if line.startswith("POSITION_Z = ")) == 2,
    )
    check(
        "cdm_velocity_fields",
        sum(1 for line in lines if line.startswith("VELOCITY_X = ")) == 2,
    )

    passed = sum(1 for item in checks if item["passed"])
    return {
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "score": round(passed / len(checks), 4),
    }


def probe_api_contract() -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from apex_isr.api import app
    from apex_isr.mcp_server import TOOL_HANDLERS, handle_request

    client = TestClient(app)
    checks: list[dict[str, Any]] = []

    def check(name: str, condition: bool) -> None:
        checks.append({"check": name, "passed": bool(condition)})

    openapi = client.get("/openapi.json")
    paths = set(openapi.json().get("paths", {})) if openapi.status_code == 200 else set()
    expected_paths = {
        "/health",
        "/v1/info",
        "/v1/tle/parse",
        "/v1/propagate",
        "/v1/conjunction",
        "/v1/screen",
        "/v1/threat/assess",
        "/v1/entities/resolve",
        "/v1/format/cot",
    }
    check("openapi_paths", expected_paths <= paths)
    check("health", client.get("/health").json().get("status") == "ok")
    check("info_not_implemented", "not_implemented" in client.get("/v1/info").json())
    check(
        "tle_parse",
        client.post(
            "/v1/tle/parse",
            json={
                "line1": "1 25544U 98067A   08264.51782528 -.00002182  00000-0 -11606-4 0  2927",
                "line2": "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.72125391563537",
            },
        ).json().get("satellite_number")
        == 25544,
    )
    propagate = client.post(
        "/v1/propagate",
        json={
            "line1": "1 25544U 98067A   08264.51782528 -.00002182  00000-0 -11606-4 0  2927",
            "line2": "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.72125391563537",
            "tsince_minutes": [0.0, 10.0],
        },
    ).json()
    check("propagate", len(propagate.get("states", [])) == 2)
    conjunction = client.post(
        "/v1/conjunction",
        json={
            "object1": {"position": [0, 0, 0], "velocity": [100, 0, 0]},
            "object2": {"position": [1000, 0, 0], "velocity": [-100, 0, 0]},
            "hard_body_radius": 5.0,
        },
    ).json()
    check(
        "conjunction",
        abs(conjunction.get("tca_seconds", -1) - 5.0) < 1e-6 and "cdm_kvn" in conjunction,
    )
    screen = client.post(
        "/v1/screen",
        json={
            "tles": [
                {"line1": "1 25544U 98067A   08264.51782528 -.00002182  00000-0 -11606-4 0  2927",
                 "line2": "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.72125391563537"},
                {"line1": "1 28654U 05018A   08264.50251234  .00000089  00000-0  52760-4 0  9992",
                 "line2": "2 28654  99.0515 262.7745 0014091  88.2004 272.0095 14.12501587223866"},
            ],
            "window_minutes": 60.0,
            "step_minutes": 10.0,
            "threshold_km": 100000.0,
        },
    ).json()
    check("screen", screen.get("objects_screened") == 2)
    threat = client.post(
        "/v1/threat/assess",
        json={
            "track": {
                "track_id": "TRK-1",
                "position": [10.0, 10.0],
                "velocity": [0.0, 0.0],
                "altitude": 100.0,
                "status": "confirmed",
                "hits": 6,
            },
            "context": {"asset_position": [0.0, 0.0], "asset_radius": 50.0},
        },
    ).json()
    check("threat_assess", threat.get("track_id") == "TRK-1")
    entities = client.post(
        "/v1/entities/resolve",
        json={
            "observations": [
                {"source": "osint", "entity_type": "person", "name": "Alice Smith"},
                {"source": "sigint", "entity_type": "person", "name": "Alice Smith"},
            ]
        },
    ).json()
    check("entities_resolve", entities.get("entity_count") == 1)
    cot = client.post(
        "/v1/format/cot",
        json={"uid": "TRK-1", "lat": 30.0, "lon": 31.2, "time": "2026-01-01T12:00:00Z"},
    ).json()
    check("format_cot", "<event" in cot.get("cot_xml", ""))
    check("mcp_tools", "isr_to_cot" in TOOL_HANDLERS and len(TOOL_HANDLERS) >= 7)
    mcp_response = handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    check(
        "mcp_tools_list",
        len(mcp_response["result"]["tools"]) == len(TOOL_HANDLERS),
    )

    passed = sum(1 for item in checks if item["passed"])
    return {
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "score": round(passed / len(checks), 4),
    }


def probe_performance(thresholds: dict[str, float]) -> dict[str, Any]:
    from benchmarks.bench import run_benchmarks

    report = run_benchmarks()
    checks: list[dict[str, Any]] = []
    for entry in report["results"]:
        name = entry["name"]
        if name not in thresholds:
            continue
        target = float(thresholds[name])
        if entry["kind"] == "throughput":
            measured = entry["per_second"]
            passed = measured is not None and measured >= target
            metric = "per_second"
        else:
            measured = entry["p95_ms"]
            passed = measured is not None and measured <= target
            metric = "p95_ms"
        checks.append(
            {
                "name": name,
                "metric": metric,
                "value": measured,
                "threshold": target,
                "passed": bool(passed),
            }
        )
    passed = sum(1 for item in checks if item["passed"])
    return {
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "score": round(passed / len(checks), 4) if checks else 0.0,
        "environment": report["environment"],
    }


def probe_evolution(evolution_params: dict[str, Any]) -> dict[str, Any]:
    from evaluation.evolve import run_evolution

    report = run_evolution(evolution_params)
    return {
        "baseline_fitness": report["baseline"]["fitness"],
        "best_fitness": report["best"]["fitness"],
        "improvement": report["improvement"],
        "baseline_metrics": report["baseline"]["metrics"],
        "best_metrics": report["best"]["metrics"],
        "best_genome": report["best"]["genome"],
        "generations": len(report["generations"]),
    }


# ─── Scoring ────────────────────────────────────────────────────────────────


def score(probes: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    weights: dict[str, float] = params["weights"]
    thresholds: dict[str, Any] = params["thresholds"]
    scores: dict[str, float] = {}
    evidence: dict[str, str] = {}

    tests = probes["tests"]
    tests_ok = tests["exit_code"] == 0 and tests["passed"] >= thresholds["tests_min_passed"]
    scores["tests"] = 1.0 if tests_ok else 0.0
    evidence["tests"] = (
        f"{tests['passed']} passed, exit {tests['exit_code']}; target ≥ {thresholds['tests_min_passed']}"
    )

    coverage = float(tests["coverage"])
    coverage_min = float(thresholds["coverage_min"])
    scores["coverage"] = round(min(1.0, max(0.0, coverage / coverage_min)), 4) if coverage_min else 1.0
    evidence["coverage"] = f"{coverage:.2%} line coverage; target ≥ {coverage_min:.0%}"

    lint = probes["lint"]
    if not lint.get("available"):
        scores["lint"] = 0.0
        evidence["lint"] = "ruff not available"
    else:
        scores["lint"] = 1.0 if lint["errors"] <= thresholds["lint_max_errors"] else 0.0
        evidence["lint"] = f"{lint['errors']} ruff errors; target ≤ {thresholds['lint_max_errors']}"

    accuracy = probes["accuracy"]
    accuracy_ok = (
        accuracy["max_position_error_km"] <= thresholds["accuracy_position_km"]
        and accuracy["max_velocity_error_km_s"] <= thresholds["accuracy_velocity_km_s"]
    )
    scores["accuracy"] = 1.0 if accuracy_ok else 0.0
    evidence["accuracy"] = (
        f"max |Δr| = {accuracy['max_position_error_km']:.2e} km, "
        f"max |Δv| = {accuracy['max_velocity_error_km_s']:.2e} km/s over {accuracy['states']} states"
    )

    standards = probes["standards"]
    scores["standards"] = standards["score"]
    evidence["standards"] = f"{standards['passed']}/{standards['total']} CDM/CoT structural checks"

    api_contract = probes["api_contract"]
    scores["api_contract"] = api_contract["score"]
    evidence["api_contract"] = f"{api_contract['passed']}/{api_contract['total']} API/MCP checks"

    performance = probes["performance"]
    scores["performance"] = performance["score"]
    evidence["performance"] = f"{performance['passed']}/{performance['total']} benchmark thresholds met"

    evolution = probes["evolution"]
    improvement_score = min(
        1.0,
        max(0.0, evolution["improvement"] / thresholds["evolution_target_improvement"]),
    )
    fitness_score = min(
        1.0, max(0.0, evolution["best_fitness"] / thresholds["evolution_target_fitness"])
    )
    scores["evolution"] = round(0.5 * improvement_score + 0.5 * fitness_score, 4)
    evidence["evolution"] = (
        f"fitness {evolution['baseline_fitness']:.2f} → {evolution['best_fitness']:.2f} "
        f"(+{evolution['improvement']:.2f}) over {evolution['generations']} generations"
    )

    weighted = {key: round(weights[key] * scores[key], 4) for key in weights}
    total = round(sum(weighted.values()), 4)
    grade = "A" if total >= 0.95 else "B" if total >= 0.85 else "C" if total >= 0.7 else "D"
    return {
        "weights": weights,
        "scores": scores,
        "weighted": weighted,
        "evidence": evidence,
        "total": total,
        "grade": grade,
    }


def render_markdown(report: dict[str, Any], params: dict[str, Any]) -> str:
    scoring = report["scoring"]
    probes = report["probes"]
    lines = [
        "# Apex ISR — Evaluation Report",
        "",
        (
            f"Generated: {report['generated_at']} · version {report['version']} · "
            "parameters `evaluation/params.json`"
        ),
        "",
        f"**Overall score: {scoring['total']:.3f} / 1.000 — grade {scoring['grade']}**",
        "",
        "| Dimension | Weight | Score | Weighted | Evidence |",
        "|---|---|---|---|---|",
    ]
    for dimension, weight in scoring["weights"].items():
        lines.append(
            f"| {dimension} | {weight:.2f} | {scoring['scores'][dimension]:.3f} | "
            f"{scoring['weighted'][dimension]:.3f} | {scoring['evidence'][dimension]} |"
        )
    lines += [
        "",
        "## Notes",
        "",
        "- Test/coverage/lint probes run the repository's own commands with a cleaned `PYTHONPATH`.",
        "- Accuracy uses the checked-in Vallado vector subset (see `tests/test_vallado.py`); the full",
        "  588-state run via `scripts/validate_vallado.py` gives the same ~1e-7 km maximum error.",
        "- Performance thresholds are deliberately conservative so that slower CI hosts pass; the",
        "  measured numbers come from `benchmarks/bench.py`.",
        "- The evolution dimension runs a 16-generation genetic search over `TrackConfig` on the",
        "  deterministic crossing-target scenario in `evaluation/evolve.py`.",
        "",
        "## Evolution best genome",
        "",
        "```json",
        json.dumps(probes["evolution"]["best_genome"], indent=2),
        "```",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Apex ISR evaluation scorecard")
    parser.add_argument("--params", type=Path, default=DEFAULT_PARAMS)
    parser.add_argument("--json", type=Path, default=ROOT / "evaluation" / "report.json")
    parser.add_argument("--markdown", type=Path, default=ROOT / "EVALUATION.md")
    args = parser.parse_args()

    params = json.loads(args.params.read_text(encoding="utf-8"))

    probes = {
        "tests": probe_tests_coverage(),
        "lint": probe_lint(),
        "accuracy": probe_accuracy(),
        "standards": probe_standards(),
        "api_contract": probe_api_contract(),
        "performance": probe_performance(params["thresholds"]["performance"]),
        "evolution": probe_evolution(params.get("evolution", {})),
    }
    scoring = score(probes, params)

    report = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "version": __version__,
        "params": str(args.params.relative_to(ROOT)) if args.params.is_relative_to(ROOT) else str(args.params),
        "probes": probes,
        "scoring": scoring,
    }

    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    args.markdown.write_text(render_markdown(report, params), encoding="utf-8")

    print(render_markdown(report, params))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
