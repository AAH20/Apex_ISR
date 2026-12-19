"""Ideal customer profiles grounded in shipped Apex ISR surfaces.

Profiles are ordered with the primary wedge first. Proof points reference
only capabilities that exist in this repository; no customer names,
contracts, revenue or adoption claims are stored here.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ICPProfile:
    """A buyer archetype, what it needs, and the shipped proof it can inspect."""

    id: str
    name: str
    priority: str
    who: str
    job: str
    pain: str
    proof: tuple[str, ...]
    first_value: str
    entry: str
    parallel_contracts: bool

    def __post_init__(self) -> None:
        if not self.id or not self.name:
            raise ValueError("ICP profile requires an id and name")
        if self.priority not in {"primary", "secondary", "community"}:
            raise ValueError(f"unknown ICP priority: {self.priority!r}")
        for field_name in ("who", "job", "pain", "first_value", "entry"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"ICP profile {self.id} requires {field_name}")
        if not isinstance(self.proof, tuple) or len(self.proof) < 3:
            raise ValueError(f"ICP profile {self.id} requires at least three proof points")
        if any(not isinstance(item, str) or not item.strip() for item in self.proof):
            raise ValueError(f"ICP profile {self.id} has an empty proof point")


ICPS: tuple[ICPProfile, ...] = (
    ICPProfile(
        id="ssa-cells",
        name="Allied space-domain awareness cells",
        priority="primary",
        who=(
            "Allied space-domain awareness desks, conjunction-screening teams and "
            "orbital-safety analysts that need local control of the analysis chain."
        ),
        job=(
            "Screen a satellite catalogue for close approaches, predict ground-station "
            "passes and produce a standards-shaped conjunction message without a "
            "black-box platform."
        ),
        pain=(
            "Closed SSA suites and per-seat tooling make reproducible local screening "
            "expensive, and cloud-only services are not usable for every environment."
        ),
        proof=(
            "POST /v1/screen: epoch-aligned pairwise screening of up to 200 TLEs",
            "POST /v1/conjunction: CDM data, CCSDS-style text and CCSDS 508.0-style KVN",
            "SGP4/SDP4 validated against Vallado AIAA 2006-6753 reference states",
            "POST /v1/passes: AOS/TCA/LOS, look angles and maximum elevation",
            "Docker image plus a self-contained offline console with no external requests",
        ),
        first_value=(
            "Load the bundled 16-object CelesTrak snapshot and run a local screening, "
            "pass prediction or CDM in one session."
        ),
        entry=(
            "Container or `apex-isr serve`; HTTP API, Python library, CLI and MCP "
            "server share the same service functions."
        ),
        parallel_contracts=True,
    ),
    ICPProfile(
        id="fusion-integrators",
        name="ISR fusion and TAK integration teams",
        priority="primary",
        who=(
            "Defense primes, system integrators and mission-software teams embedding "
            "ISR analytics in a larger operations stack."
        ),
        job=(
            "Add sensor fusion, cross-INT entity resolution, threat scoring and "
            "Cursor-on-Target output to an existing workflow without replacing it."
        ),
        pain=(
            "Proprietary fusion stacks lock integrations to closed data models, opaque "
            "licensing and vendor-specific deployment paths."
        ),
        proof=(
            "Extended, adaptive, robust and unscented Kalman filters plus track lifecycle management",
            "POST /v1/entities/resolve across HUMINT, SIGINT, GEOINT, OSINT, MASINT and CYBINT",
            "POST /v1/threat/assess returns a score, intent and behavior pattern",
            "POST /v1/format/cot emits CoT v2.0 XML for TAK-family clients",
            "AGPL-3.0 core; runtime dependencies limited to numpy and sgp4",
        ),
        first_value=(
            "Import the Python modules or call the HTTP/MCP surfaces inside a local "
            "proof-of-concept against the bundled catalogue and sample observations."
        ),
        entry=(
            "Python package, HTTP API and MCP stdio server; container image for "
            "deployment inside a pilot perimeter."
        ),
        parallel_contracts=True,
    ),
    ICPProfile(
        id="site-risk",
        name="Site, route and aviation risk teams",
        priority="secondary",
        who=(
            "Critical-infrastructure, port, aviation and logistics risk teams watching "
            "fixed sites or recurring routes across several locations."
        ),
        job=(
            "Pull current hazards, verified conflict zones and nearby air traffic "
            "around coordinates into an API-driven monitoring workflow."
        ),
        pain=(
            "Threat context is scattered across feeds with incompatible schemas, and "
            "browser-only dashboards do not integrate with internal alerting."
        ),
        proof=(
            "GET /v1/live/hazards: USGS, NASA EONET, GDACS, NOAA NHC and WHO outbreaks",
            "GET /v1/live/events: GeoConfirmed conflicts plus GDELT headlines and optional UCDP",
            "GET /v1/live/aviation: ADS-B, OurAirports and FAA NAS within 250 nm",
            "Live feeds view with per-source health and partial-failure degradation",
        ),
        first_value=(
            "Query live hazards, events or aviation around a site's coordinates and "
            "read per-source status in the same response."
        ),
        entry=(
            "HTTP API and the Live feeds console view; server-side fetching keeps "
            "the browser free of third-party calls."
        ),
        parallel_contracts=True,
    ),
    ICPProfile(
        id="research-labs",
        name="OSINT research and university labs",
        priority="community",
        who=(
            "University research groups, open-source intelligence analysts and "
            "independent researchers studying orbital geometry and fusion methods."
        ),
        job=(
            "Teach, reproduce and extend orbital mechanics and ISR analysis using "
            "inspectable code, real element sets and deterministic tests."
        ),
        pain=(
            "Research and coursework are constrained by paid data feeds, closed "
            "reference implementations and demos that need internet access."
        ),
        proof=(
            "Bundled real CelesTrak snapshot with provenance metadata",
            "Offline console rendered from bundled Natural Earth land data",
            "Vallado validation script and golden reference states",
            "AGPL-3.0 licence with installable library, API, CLI and MCP server",
        ),
        first_value=(
            "Clone the repository and run the test suite and console with no "
            "external services or API keys."
        ),
        entry=(
            "Open source under AGPL-3.0; extend via the Python package and report "
            "issues against the repository."
        ),
        parallel_contracts=False,
    ),
)

_BY_ID = {profile.id: profile for profile in ICPS}


def get_icp(icp_id: str) -> ICPProfile | None:
    """Return the registered profile for ``icp_id`` or None for an unknown id."""
    return _BY_ID.get(icp_id)
