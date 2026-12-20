"""Buyer evaluation briefs and procurement checks grounded in shipped facts.

The brief is assembled only from the ICP registry, the growth-measure registry
and the procurement checklist below. It contains no customer names, contracts,
revenue, adoption claims or invented relationships.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TypedDict

from .evidence import build_evidence_pack
from .icp import BUYER_SIGNALS, get_icp, match_profiles
from .measures import get_measure
from .runbook import build_evaluation_runbook
from .trust import TRUST_FACTS, TRUST_FLOW

_PRIORITY_LABELS = {
    "primary": "Primary wedge",
    "secondary": "Secondary wedge",
    "community": "Community",
}


@dataclass(frozen=True)
class ProcurementCheck:
    """One buyer due-diligence fact derived from the shipped repository."""

    id: str
    label: str
    detail: str


class BuyerBrief(TypedDict):
    """Deterministic markdown brief plus its fit context."""

    profile_id: str
    profile_name: str
    title: str
    priority: str
    selected_signals: list[str]
    matched_signals: list[str]
    matched_count: int
    coverage: Decimal | None
    markdown: str


PROCUREMENT_CHECKS: tuple[ProcurementCheck, ...] = (
    ProcurementCheck(
        id="licence",
        label="Licence",
        detail="AGPL-3.0; the source is public and inspectable.",
    ),
    ProcurementCheck(
        id="runtime",
        label="Runtime",
        detail=(
            "Python 3.10–3.12. Core dependencies are numpy and sgp4; the HTTP API "
            "adds FastAPI."
        ),
    ),
    ProcurementCheck(
        id="deployment",
        label="Deployment",
        detail=(
            "Docker image or `apex-isr serve`; the console is self-contained and makes "
            "no external requests (live feeds are optional)."
        ),
    ),
    ProcurementCheck(
        id="data",
        label="Data",
        detail=(
            "Bundled CelesTrak snapshot (16 objects); optional server-side public feeds "
            "with per-source status and short in-process caches."
        ),
    ),
    ProcurementCheck(
        id="interfaces",
        label="Interfaces",
        detail=(
            "HTTP API with an OpenAPI schema, Python library, CLI and MCP stdio server "
            "sharing one service layer."
        ),
    ),
    ProcurementCheck(
        id="outputs",
        label="Outputs",
        detail=(
            "CDM and CCSDS-style text/KVN, CoT v2.0 XML, JSON and the self-contained "
            "console."
        ),
    ),
    ProcurementCheck(
        id="not-included",
        label="Not included",
        detail=(
            "Authentication, persistent storage, multi-tenancy, classified network "
            "access, operational tasking or surveillance."
        ),
    ),
)


def _signal_label(signal_id: str) -> str:
    for signal in BUYER_SIGNALS:
        if signal.id == signal_id:
            return signal.label
    return signal_id


def build_buyer_brief(
    profile_id: str, signals: list[str] | tuple[str, ...], *, version: str
) -> BuyerBrief:
    """Build a deterministic markdown buyer brief for one ICP profile.

    ``signals`` is validated against the buyer-signal registry; unknown signal ids
    raise ``ValueError`` exactly as profile matching does. The coverage value is
    returned as a ``Decimal`` (or ``None`` when no signals are selected).
    """
    profile = get_icp(profile_id)
    if profile is None:
        raise ValueError(f"unknown ICP profile: {profile_id!r}")
    matches = match_profiles(signals)
    match = next(item for item in matches if item.profile_id == profile_id)
    selected = list(dict.fromkeys(signals))
    title = f"Buyer evaluation brief — {profile.name}"
    coverage = match.coverage

    lines: list[str] = [
        f"# {title}",
        "",
        (
            f"Generated from the public Apex ISR buyer-fit registry (v{version}). "
            "This is a buyer archetype grounded in shipped repository surfaces, not a "
            "named customer."
        ),
        "",
        f"- Priority: {_PRIORITY_LABELS[profile.priority]}",
    ]
    if selected:
        share = coverage * Decimal(100) if coverage is not None else Decimal(0)
        lines.append(
            f"- Fit: {match.matched_count} of {len(selected)} selected signals matched "
            f"({share:.1f}%)"
        )
        if match.matched:
            labels = "; ".join(_signal_label(signal) for signal in match.matched)
            lines.append(f"- Matched signals: {labels}")
        else:
            lines.append("- Matched signals: none")
    else:
        lines.append("- Fit signals: none selected (profile unranked)")

    lines.extend(["", "## Who this is for", profile.who])
    lines.extend(["", "## Job to be done", profile.job])
    lines.extend(["", "## Pain", profile.pain])
    lines.extend(["", "## Buying triggers"])
    lines.extend(f"- {item}" for item in profile.triggers)
    lines.extend(["", "## What you can evaluate"])
    lines.extend(f"- {item}" for item in profile.evaluation)
    lines.extend(["", "## Shipped proof points"])
    lines.extend(f"- {item}" for item in profile.proof)
    lines.extend(["", "## First value", profile.first_value])
    lines.extend(["", "## Entry path", profile.entry])
    lines.extend(["", "## Expansion playbook"])
    lines.extend(
        f"{index}. {item}"
        for index, item in enumerate(profile.expansion_playbook, start=1)
    )
    lines.extend(["", "## Not a fit", profile.disqualifier])
    lines.extend(["", "## Measures for success"])
    for measure_id in ("time_to_parallel_contracts", "growth_rate"):
        measure = get_measure(measure_id)
        if measure is None:  # pragma: no cover - registry invariant
            raise RuntimeError(f"missing growth measure: {measure_id}")
        lines.extend(
            [
                "",
                f"### {measure.name} ({measure.unit})",
                measure.definition,
                "",
                f"Formula: {measure.formula}",
                "",
                f"Edge cases: {measure.edge_case}",
            ]
        )
    lines.extend(
        [
            "",
            (
                "The console workbench default scenario is illustrative synthetic input; "
                "it is not company data, and no customer, contract, revenue or adoption "
                "result is asserted in this brief."
            ),
            "",
            "## Suggested evaluation runbook",
        ]
    )
    runbook = build_evaluation_runbook(selected, version=version)
    for step in runbook["steps"]:
        lines.extend(["", f"### {step['order']}. {step['title']}", "", step["detail"]])
        for command in step["commands"]:
            lines.extend(["", "```bash", command, "```"])
        lines.extend(["", f"Done when: {step['done_when']}"])
    lines.extend(["", "## Evidence behind your signals"])
    evidence = build_evidence_pack(selected, version=version)
    for item in evidence["items"]:
        lines.extend(
            [
                "",
                f"### {item['signal_label']} — {item['claim']}",
                "",
                f"- Artifact: {item['artifact']}",
                f"- Verify: {item['verify']}",
                f"- Boundary: {item['boundary']}",
            ]
        )
        for command in item["commands"]:
            lines.extend(["", "```bash", command, "```"])
    lines.extend(["", "## Procurement and deployment checks"])
    lines.extend(
        f"- **{check.label}:** {check.detail}" for check in PROCUREMENT_CHECKS
    )
    lines.extend(["", "## Trust and data boundaries", ""])
    for step in TRUST_FLOW:
        lines.append(f"- **{step.label}:** {step.detail}")
    for fact in TRUST_FACTS:
        lines.extend(
            [
                "",
                f"### {fact.topic}",
                "",
                fact.summary,
                "",
                f"Boundary: {fact.boundary}",
            ]
        )
    lines.append("")

    return {
        "profile_id": profile.id,
        "profile_name": profile.name,
        "title": title,
        "priority": profile.priority,
        "selected_signals": selected,
        "matched_signals": list(match.matched),
        "matched_count": match.matched_count,
        "coverage": coverage,
        "markdown": "\n".join(lines),
    }
