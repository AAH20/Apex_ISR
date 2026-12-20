"""Trust and data-boundary facts for buyer due diligence.

These statements describe what the repository does and does not provide.
They are factual boundaries authored alongside the code, not certifications.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TrustFact:
    """One trust or data-handling topic with an explicit boundary."""

    id: str
    topic: str
    summary: str
    boundary: str


@dataclass(frozen=True)
class TrustFlowStep:
    """One node in the runtime data-flow explanation."""

    id: str
    label: str
    detail: str


TRUST_FLOW: tuple[TrustFlowStep, ...] = (
    TrustFlowStep(
        id="console",
        label="Browser console",
        detail=(
            "Self-contained ES modules and Canvas 2D; bundled catalog and world data; "
            "no third-party scripts, fonts, analytics or telemetry."
        ),
    ),
    TrustFlowStep(
        id="api",
        label="Local FastAPI service",
        detail=(
            "Stateless calculation, buyer-fit and growth endpoints; no database, "
            "accounts or saved scenarios."
        ),
    ),
    TrustFlowStep(
        id="public-feeds",
        label="Public sources (optional)",
        detail=(
            "Live endpoints fetch public feeds server-side; per-source failures do not "
            "block the offline console or calculation surfaces."
        ),
    ),
)

TRUST_FACTS: tuple[TrustFact, ...] = (
    TrustFact(
        id="browser-boundary",
        topic="Browser network boundary",
        summary=(
            "The console is self-contained: no CDN, web fonts, analytics or telemetry; "
            "it calls only the same-origin API."
        ),
        boundary=(
            "Serve it over TLS at your gateway; the bundled server listens on plain "
            "HTTP by default."
        ),
    ),
    TrustFact(
        id="server-egress",
        topic="Server egress",
        summary=(
            "Only live-feed and live-catalog endpoints call external public sources; the "
            "bundled catalog, propagation, formats and buyer/growth endpoints work "
            "without egress."
        ),
        boundary=(
            "Live calls depend on public providers and may rate-limit or fail; allowlist "
            "their hosts at your network edge."
        ),
    ),
    TrustFact(
        id="auth-tenancy",
        topic="Authentication and tenancy",
        summary=(
            "No authentication, roles or multi-tenancy are built in; the service is "
            "designed for a trusted network segment."
        ),
        boundary=(
            "Deploy behind your gateway for SSO, RBAC, rate limits and tenant isolation; "
            "do not expose it directly to the internet."
        ),
    ),
    TrustFact(
        id="storage-retention",
        topic="Storage and retention",
        summary=(
            "Application state is in-memory and request-scoped: no database, accounts, "
            "uploads or saved buyer scenarios."
        ),
        boundary=(
            "Platform and uvicorn access logs may contain client IPs and request paths; "
            "set retention at your infrastructure."
        ),
    ),
    TrustFact(
        id="credentials",
        topic="Credentials",
        summary=(
            "No API keys are bundled; the core surfaces and console need none. An "
            "optional UCDP_ACCESS_TOKEN can enable one additional live feed."
        ),
        boundary=(
            "Optional tokens come from environment variables; supply your own and keep "
            "them out of source control."
        ),
    ),
    TrustFact(
        id="dependencies",
        topic="Runtime and supply chain",
        summary=(
            "Python 3.10–3.12; runtime dependencies are numpy, the MIT-licensed sgp4 "
            "reference implementation and FastAPI/uvicorn for HTTP."
        ),
        boundary=(
            "No SBOM or independent security audit is shipped; generate and review per "
            "your supply-chain process."
        ),
    ),
    TrustFact(
        id="licence",
        topic="Licence obligations",
        summary=(
            "AGPL-3.0: source is public and inspectable; modifications offered over a "
            "network must offer corresponding source to users."
        ),
        boundary=(
            "Provided without warranty; confirm obligations with your own counsel — this "
            "is not legal or compliance advice."
        ),
    ),
    TrustFact(
        id="export-data",
        topic="Data class and export control",
        summary=(
            "Unclassified, public-source data only; no classified data, credentials or "
            "operational tasking are included."
        ),
        boundary=(
            "Export-control classification depends on your end use and jurisdiction; "
            "this repository makes no export determination."
        ),
    ),
    TrustFact(
        id="disclosure",
        topic="Vulnerability disclosure",
        summary="Report suspected security issues privately to aah@a2zsoc.com.",
        boundary=(
            "No bug bounty, response SLA or formal vulnerability programme is offered."
        ),
    ),
)
