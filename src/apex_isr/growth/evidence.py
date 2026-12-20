"""Signal-level evidence registry linking each buyer claim to a shipped artifact."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypedDict

from .icp import BUYER_SIGNALS, match_profiles


@dataclass(frozen=True)
class EvidenceItem:
    """One inspectable claim tied to a shipped artifact and verification path."""

    id: str
    signal_id: str
    claim: str
    artifact: str
    verify: str
    commands: tuple[str, ...]
    boundary: str


class EvidenceItemPayload(TypedDict):
    order: int
    id: str
    signal_id: str
    signal_label: str
    claim: str
    artifact: str
    verify: str
    commands: list[str]
    boundary: str


class EvidencePack(TypedDict):
    version: str
    selected_signals: list[str]
    item_count: int
    items: list[EvidenceItemPayload]


EVIDENCE_ITEMS: tuple[EvidenceItem, ...] = (
    EvidenceItem(
        id="offline-console",
        signal_id="offline",
        claim="Self-contained browser console with no external asset or font requests",
        artifact="src/apex_isr/static/",
        verify=(
            "Keep http://127.0.0.1:8000 running, block external network access and "
            "reload; the console, bundled catalog and globe render from bundled assets."
        ),
        commands=(),
        boundary="Live feed panels require server-side network access and are optional.",
    ),
    EvidenceItem(
        id="offline-snapshot",
        signal_id="offline",
        claim="Bundled catalog snapshot and world data ship with the console",
        artifact="src/apex_isr/static/catalog.json, src/apex_isr/static/world.js",
        verify=(
            "The Snapshot card reads CelesTrak · 7 LEO / 4 MEO / 5 GEO, and the globe "
            "renders world geometry from bundled world data."
        ),
        commands=(),
        boundary="The snapshot is a bundled sample, not a live ephemeris.",
    ),
    EvidenceItem(
        id="standards-cot",
        signal_id="standards",
        claim="CoT v2.0 XML formatter exposed as CLI and API",
        artifact="src/isr/cot.py, POST /v1/format/cot",
        verify="Run the command and inspect the CoT XML it prints.",
        commands=("apex-isr cot --uid TRK-1 --lat 30 --lon 31 --callsign EAGLE",),
        boundary="CoT v2.0 only; no classified transport.",
    ),
    EvidenceItem(
        id="standards-cdm",
        signal_id="standards",
        claim="CDM and CCSDS-style text/KVN output for conjunction reports",
        artifact="src/isr/cot.py, POST /v1/conjunction",
        verify=(
            "Run the formatter tests; they cover the CDM/CCSDS KVN output used by "
            "POST /v1/conjunction."
        ),
        commands=("pytest -q tests/test_cot.py",),
        boundary="Message formatting only; no RF tasking or connector messages.",
    ),
    EvidenceItem(
        id="embed-surfaces",
        signal_id="embed",
        claim="HTTP API, CLI, Python package and MCP stdio server share one service layer",
        artifact="src/apex_isr/api.py, cli.py, mcp_server.py, service.py",
        verify="Save the OpenAPI schema and start the MCP server in a separate terminal.",
        commands=(
            "curl -s http://127.0.0.1:8000/openapi.json > /tmp/apex-isr-openapi.json",
            "apex-isr mcp",
        ),
        boundary="No built-in authentication, authorization, persistence or multi-tenancy.",
    ),
    EvidenceItem(
        id="live-aggregation",
        signal_id="live-feeds",
        claim="Server-side aggregation of public feeds with per-source status",
        artifact="src/apex_isr/live.py, GET /v1/live/hazards, /events, /aviation",
        verify="Query hazards, events and aviation and inspect each source's status.",
        commands=(
            "curl -s \"http://127.0.0.1:8000/v1/live/hazards?limit=25\" | python -m json.tool",
            "curl -s \"http://127.0.0.1:8000/v1/live/events?limit=15\" | python -m json.tool",
            "curl -s \"http://127.0.0.1:8000/v1/live/aviation?lat=30.0444&lon=31.2357&radius_nm=250\" | python -m json.tool",
        ),
        boundary=(
            "Upstream public sources can rate-limit or fail; no source guarantees or "
            "keys are bundled."
        ),
    ),
    EvidenceItem(
        id="multi-site-scope",
        signal_id="multi-site",
        claim="Stateless, coordinate-scoped endpoints reusable for multiple sites from one deployment",
        artifact="GET /v1/live/aviation, POST /v1/passes",
        verify="Query a second coordinate set against the same running service.",
        commands=(
            "curl -s \"http://127.0.0.1:8000/v1/live/aviation?lat=51.4700&lon=-0.4543&radius_nm=250\" | python -m json.tool",
        ),
        boundary="No stored site registry, alert subscriptions or per-tenant quotas.",
    ),
    EvidenceItem(
        id="research-sgp4",
        signal_id="research",
        claim="MIT sgp4 propagation cross-checked against Vallado reference states",
        artifact="scripts/validate_vallado.py, tests/test_vallado.py",
        verify=(
            "Run the validation test; bring SGP4-VER.TLE and tcppver.out for the full "
            "comparison."
        ),
        commands=(
            "pytest -q tests/test_vallado.py",
            "python scripts/validate_vallado.py SGP4-VER.TLE tcppver.out",
        ),
        boundary="Reference files are not bundled; no astrodynamics certification.",
    ),
    EvidenceItem(
        id="research-evaluation",
        signal_id="research",
        claim="Deterministic evaluation and benchmark scripts ship with the repository",
        artifact="evaluation/run_evaluation.py, evaluation/report.json, benchmarks/bench.py",
        verify="Regenerate the evaluation report.",
        commands=("python evaluation/run_evaluation.py",),
        boundary="Self-evaluation against repository checks, not an independent audit.",
    ),
)

_SIGNAL_LABELS = {signal.id: signal.label for signal in BUYER_SIGNALS}
_SIGNAL_ORDER = {signal.id: index for index, signal in enumerate(BUYER_SIGNALS)}
if {item.signal_id for item in EVIDENCE_ITEMS} != set(_SIGNAL_ORDER):  # pragma: no cover
    raise RuntimeError("every buyer signal requires at least one evidence item")
if [
    _SIGNAL_ORDER[item.signal_id] for item in EVIDENCE_ITEMS
] != sorted(_SIGNAL_ORDER[item.signal_id] for item in EVIDENCE_ITEMS):  # pragma: no cover
    raise RuntimeError("evidence items must follow buyer-signal registry order")


def build_evidence_pack(
    signals: list[str] | tuple[str, ...], *, version: str
) -> EvidencePack:
    """Return inspectable evidence for the selected signals (all signals when empty)."""
    match_profiles(signals)
    selected = list(dict.fromkeys(signals))
    wanted = set(selected)
    items: list[EvidenceItemPayload] = []
    for item in EVIDENCE_ITEMS:
        if selected and item.signal_id not in wanted:
            continue
        items.append(
            {
                "order": len(items) + 1,
                "id": item.id,
                "signal_id": item.signal_id,
                "signal_label": _SIGNAL_LABELS[item.signal_id],
                "claim": item.claim,
                "artifact": item.artifact,
                "verify": item.verify,
                "commands": list(item.commands),
                "boundary": item.boundary,
            }
        )
    return {
        "version": version,
        "selected_signals": selected,
        "item_count": len(items),
        "items": items,
    }
