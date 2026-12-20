"""Suggested evaluation runbook generated from buyer signals and shipped surfaces.

Every command references a documented CLI, endpoint or repository path. The
runbook is a suggested sequence; it is not a support plan or SLA.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TypedDict

from .icp import BUYER_SIGNALS, match_profiles


@dataclass(frozen=True)
class RunbookStep:
    """One ordered evaluation step with optional copyable commands."""

    id: str
    title: str
    detail: str
    commands: tuple[str, ...]
    done_when: str
    scope: str = "core"
    signals: tuple[str, ...] = ()


class RunbookStepPayload(TypedDict):
    order: int
    id: str
    title: str
    scope: str
    focus_signals: list[str]
    detail: str
    commands: list[str]
    done_when: str


class EvaluationRunbook(TypedDict):
    version: str
    selected_signals: list[str]
    step_count: int
    steps: list[RunbookStepPayload]


def _brief_command(selected: list[str]) -> str:
    payload = json.dumps(
        {"profile_id": "ssa-cells", "signals": selected}, separators=(",", ":")
    )
    return (
        "curl -s -X POST http://127.0.0.1:8000/v1/buyers/brief "
        "-H 'Content-Type: application/json' "
        f"-d '{payload}' | python -m json.tool"
    )


_CORE_STEPS: tuple[RunbookStep, ...] = (
    RunbookStep(
        id="setup",
        title="Install and run the offline baseline",
        detail=(
            "Clone the public repository, create a virtual environment and install the "
            "API and dev extras. No credentials or external services are required for "
            "this step."
        ),
        commands=(
            "git clone https://github.com/AAH20/Apex_ISR.git && cd Apex_ISR",
            "python -m venv .venv && source .venv/bin/activate",
            'pip install -e ".[api,dev]"',
        ),
        done_when="Install completes without errors in the repository root.",
    ),
    RunbookStep(
        id="baseline",
        title="Run the offline test suite",
        detail=(
            "Run the bundled tests before choosing an integration path. They exercise "
            "the calculation kernels, API, console assets, buyer-fit registry and "
            "growth measures without requiring live feeds."
        ),
        commands=("pytest -q",),
        done_when="The test suite passes without requiring external API keys.",
    ),
    RunbookStep(
        id="serve",
        title="Start the console and API",
        detail=(
            "In one terminal, start the local server and keep it running for the "
            "remaining steps. The console is served at http://127.0.0.1:8000/."
        ),
        commands=("apex-isr serve --host 127.0.0.1 --port 8000",),
        done_when="The server reports it is listening on 127.0.0.1:8000.",
    ),
    RunbookStep(
        id="fit-context",
        title="Inspect the buyer-fit registry and rank profiles",
        detail=(
            "In a second terminal, confirm the service is healthy and list the buyer-fit "
            "registry: profiles, buyer signals, procurement checks and measure "
            "definitions. The market view is at http://127.0.0.1:8000/#buyers."
        ),
        commands=(
            "curl -s http://127.0.0.1:8000/health",
            "curl -s http://127.0.0.1:8000/v1/buyers | python -m json.tool",
        ),
        done_when=(
            "`/health` returns 200 and `/v1/buyers` lists four profiles, six signals "
            "and seven procurement checks."
        ),
    ),
    RunbookStep(
        id="offline-console",
        title="Verify the offline console and bundled data",
        detail=(
            "Disconnect networking and reload http://127.0.0.1:8000/#buyers. The console, "
            "bundled catalog, globe and buyer surfaces should render; live-feed panels "
            "are optional and report unavailable sources individually."
        ),
        commands=(),
        done_when=(
            "The Overview and Who it's for views render with networking disabled and no "
            "page failure depends on a live feed."
        ),
        scope="signal",
        signals=("offline",),
    ),
    RunbookStep(
        id="standards-outputs",
        title="Inspect standards-shaped outputs",
        detail=(
            "Generate a CoT v2.0 XML track from the CLI. For CDM and CCSDS-style text/KVN "
            "outputs, use the API console or POST /v1/conjunction with two ECI state "
            "vectors."
        ),
        commands=("apex-isr cot --uid TRK-1 --lat 30 --lon 31 --callsign EAGLE",),
        done_when="CoT XML is printed and a conjunction response includes `cdm_kvn`.",
        scope="signal",
        signals=("standards",),
    ),
    RunbookStep(
        id="integration-surfaces",
        title="Exercise the integration surfaces",
        detail=(
            "Save the OpenAPI schema, then run `apex-isr mcp` in a separate terminal to "
            "inspect the stdio JSON-RPC tools. The HTTP API, Python package, CLI and MCP "
            "server share the service layer."
        ),
        commands=(
            "curl -s http://127.0.0.1:8000/openapi.json > /tmp/apex-isr-openapi.json",
            "apex-isr mcp",
        ),
        done_when=(
            "The OpenAPI schema is saved and `apex-isr mcp` starts and lists tools over "
            "JSON-RPC."
        ),
        scope="signal",
        signals=("embed",),
    ),
    RunbookStep(
        id="live-public-feeds",
        title="Query live public feeds and inspect source status",
        detail=(
            "Query hazards and aviation around coordinates; `/v1/live/events` covers "
            "verified conflicts and headlines. Responses include per-source status and "
            "may return 502 only when every source in a group fails."
        ),
        commands=(
            'curl -s "http://127.0.0.1:8000/v1/live/hazards?limit=25" | python -m json.tool',
            'curl -s "http://127.0.0.1:8000/v1/live/aviation?lat=30.0444&lon=31.2357&radius_nm=250" | python -m json.tool',
        ),
        done_when=(
            "At least one source reports data or a per-source failure; the response "
            "shape is inspectable."
        ),
        scope="signal",
        signals=("live-feeds",),
    ),
    RunbookStep(
        id="second-site",
        title="Compare a second site or mission context",
        detail=(
            "Repeat a coordinate-scoped query with different latitude/longitude values "
            "against the same running service; no per-site deployment is required."
        ),
        commands=(
            'curl -s "http://127.0.0.1:8000/v1/live/aviation?lat=51.4700&lon=-0.4543&radius_nm=250" | python -m json.tool',
        ),
        done_when=(
            "A second coordinate query returns the same response shape as the first site."
        ),
        scope="signal",
        signals=("multi-site",),
    ),
    RunbookStep(
        id="numerical-evidence",
        title="Inspect and reproduce numerical evidence",
        detail=(
            "Run the focused numerical and growth tests. The Vallado comparison script "
            "expects reference files you supply (`SGP4-VER.TLE tcppver.out`), which are "
            "not bundled."
        ),
        commands=(
            "pytest -q tests/test_vallado.py tests/test_growth.py",
            "python scripts/validate_vallado.py SGP4-VER.TLE tcppver.out",
        ),
        done_when=(
            "Focused tests pass; if reference files are present, the Vallado script runs "
            "and reports comparisons."
        ),
        scope="signal",
        signals=("research",),
    ),
    RunbookStep(
        id="growth-workbench",
        title="Exercise the growth workbench",
        detail=(
            "Open http://127.0.0.1:8000/#buyers and run Compute measures on the labelled "
            "illustrative scenario. Inspect median time to parallel, adoption milestones "
            "and contract-start growth derived from the same spans."
        ),
        commands=(),
        done_when=(
            "KPI tiles, the parallel adoption curve and derived contract-start growth "
            "render."
        ),
    ),
    RunbookStep(
        id="buyer-brief",
        title="Generate a buyer brief with your signal context",
        detail=(
            "Build the markdown brief for the primary profile using the selected signals; "
            "the console's Buyer brief dialog can copy or download the document, and "
            "the brief includes this runbook."
        ),
        commands=(),
        done_when=(
            "The response includes `markdown`, `title` and coverage; the dialog can copy "
            "or download it."
        ),
    ),
    RunbookStep(
        id="decision",
        title="Decide against explicit exit criteria",
        detail=(
            "Proceed only if baseline tests, the health check, your selected "
            "signal-specific steps and the buyer brief all succeeded, and the profile's "
            "Not a fit boundary is acceptable. This runbook is a suggested evaluation "
            "sequence, not a support plan, SLA or production-readiness claim."
        ),
        commands=(),
        done_when=(
            "You can point to the output of each step and the Not a fit boundary for the "
            "chosen profile."
        ),
    ),
)

_SIGNAL_STEPS: dict[str, RunbookStep] = {
    step.signals[0]: step
    for step in _CORE_STEPS
    if step.scope == "signal"
}
_SIGNAL_ORDER = tuple(signal.id for signal in BUYER_SIGNALS)
if set(_SIGNAL_STEPS) != set(_SIGNAL_ORDER):  # pragma: no cover - registry invariant
    raise RuntimeError("every buyer signal requires exactly one runbook step")


def build_evaluation_runbook(
    signals: list[str] | tuple[str, ...], *, version: str
) -> EvaluationRunbook:
    """Build the ordered evaluation runbook for the selected buyer signals.

    Validation is delegated to ``match_profiles`` so unknown or non-string signals
    fail the same way they do for profile matching.
    """
    match_profiles(signals)
    selected = list(dict.fromkeys(signals))
    ordered: list[RunbookStep] = []
    for step in _CORE_STEPS:
        if step.scope == "signal":
            continue
        if step.id == "growth-workbench":
            for signal_id in _SIGNAL_ORDER:
                if signal_id in selected:
                    ordered.append(_SIGNAL_STEPS[signal_id])
        ordered.append(step)

    steps: list[RunbookStepPayload] = []
    for order, step in enumerate(ordered, start=1):
        commands = list(step.commands)
        if step.id == "buyer-brief":
            commands = [_brief_command(selected)]
        steps.append(
            {
                "order": order,
                "id": step.id,
                "title": step.title,
                "scope": step.scope,
                "focus_signals": list(step.signals),
                "detail": step.detail,
                "commands": commands,
                "done_when": step.done_when,
            }
        )
    return {
        "version": version,
        "selected_signals": selected,
        "step_count": len(steps),
        "steps": steps,
    }
