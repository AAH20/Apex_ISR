"""Ideal customer profiles grounded in shipped Apex ISR surfaces.

Profiles are ordered with the primary wedge first. Proof points reference
only capabilities that exist in this repository; no customer names,
contracts, revenue or adoption claims are stored here.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

_BUYER_FIELDS = ("who", "job", "pain", "first_value", "entry", "disqualifier")
_PRIORITY_ORDER = {"primary": 0, "secondary": 1, "community": 2}


@dataclass(frozen=True)
class BuyerSignal:
    """A buyer need used to rank the ideal-customer profiles."""

    id: str
    label: str
    detail: str

    def __post_init__(self) -> None:
        for field_name in ("id", "label", "detail"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"buyer signal requires {field_name}")


BUYER_SIGNALS: tuple[BuyerSignal, ...] = (
    BuyerSignal(
        id="offline",
        label="Offline or air-gapped analysis",
        detail="Run the console and APIs locally without external calls; live feeds remain optional.",
    ),
    BuyerSignal(
        id="standards",
        label="Standards-shaped output",
        detail="Need CDM data, CCSDS-style messages or CoT v2.0 XML for TAK-family clients.",
    ),
    BuyerSignal(
        id="embed",
        label="Embed in an existing stack",
        detail="Integrate through the HTTP API, Python library, CLI or MCP stdio server.",
    ),
    BuyerSignal(
        id="live-feeds",
        label="Live public feeds",
        detail="Pull hazards, conflict zones or nearby air traffic around coordinates.",
    ),
    BuyerSignal(
        id="multi-site",
        label="Multiple sites or concurrent missions",
        detail="Reuse one deployment across sites, workstreams or screening missions.",
    ),
    BuyerSignal(
        id="research",
        label="Research and reproducibility",
        detail="Teach, reproduce or extend the analysis with bundled data and deterministic tests.",
    ),
)
_SIGNAL_IDS = frozenset(signal.id for signal in BUYER_SIGNALS)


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
    triggers: tuple[str, ...]
    evaluation: tuple[str, ...]
    expansion_playbook: tuple[str, ...]
    disqualifier: str
    fit_signals: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.id or not self.name:
            raise ValueError("ICP profile requires an id and name")
        if self.priority not in _PRIORITY_ORDER:
            raise ValueError(f"unknown ICP priority: {self.priority!r}")
        for field_name in _BUYER_FIELDS:
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"ICP profile {self.id} requires {field_name}")
        if not isinstance(self.proof, tuple) or len(self.proof) < 3:
            raise ValueError(f"ICP profile {self.id} requires at least three proof points")
        if any(not isinstance(item, str) or not item.strip() for item in self.proof):
            raise ValueError(f"ICP profile {self.id} has an empty proof point")
        for field_name, minimum in (
            ("triggers", 2),
            ("evaluation", 3),
            ("expansion_playbook", 2),
        ):
            value = getattr(self, field_name)
            if not isinstance(value, tuple) or len(value) < minimum:
                raise ValueError(
                    f"ICP profile {self.id} requires at least {minimum} {field_name}"
                )
            if any(not isinstance(item, str) or not item.strip() for item in value):
                raise ValueError(f"ICP profile {self.id} has an empty {field_name} item")
        if any("→" not in item for item in self.evaluation):
            raise ValueError(
                f"ICP profile {self.id} evaluation items must pair question → evidence"
            )
        if not isinstance(self.fit_signals, tuple) or len(self.fit_signals) < 2:
            raise ValueError(f"ICP profile {self.id} requires at least two fit signals")
        if len(set(self.fit_signals)) != len(self.fit_signals):
            raise ValueError(f"ICP profile {self.id} has duplicate fit signals")
        if not set(self.fit_signals) <= _SIGNAL_IDS:
            raise ValueError(f"ICP profile {self.id} references an unknown fit signal")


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
        triggers=(
            "A new conjunction-screening requirement or a closed-suite renewal forces a local, reproducible workflow.",
            "An air-gapped or low-connectivity analysis environment cannot depend on a cloud-only service.",
            "A standards-facing deliverable needs CDM data, CCSDS-style text or CCSDS KVN output.",
        ),
        evaluation=(
            "Can we run the whole screen locally? → Docker image plus an offline console whose assets make no external requests.",
            "Does the output match a conjunction workflow? → POST /v1/screen, POST /v1/conjunction, CDM and CCSDS 508.0-style KVN.",
            "How is propagation credibility checked? → SGP4/SDP4 validated against Vallado AIAA 2006-6753 reference states with a reproducible test suite.",
        ),
        expansion_playbook=(
            "Land one reproducible screening or pass-planning mission with the bundled catalogue and the buyer's element sets.",
            "Before the first mission ends, open a second concurrent workstream such as conjunction triage or ground-station pass planning.",
            "Record the actual parallel start date, compute days to parallel, and review contract-start growth each quarter.",
        ),
        disqualifier=(
            "Not for classified networks, operational targeting, sensor tasking or covert collection. "
            "The repository works with public element sets and unclassified data only."
        ),
        fit_signals=("offline", "standards", "multi-site"),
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
        triggers=(
            "An integration programme needs an open, inspectable fusion module before committing to a platform vendor.",
            "A TAK-family workflow needs CoT output or entity resolution that existing tools do not expose.",
            "A pilot requires local deployment inside a controlled network segment without a managed cloud dependency.",
        ),
        evaluation=(
            "Can we embed it in our stack? → Python library, HTTP API, CLI and MCP stdio server share one service layer.",
            "Does it speak TAK? → POST /v1/format/cot emits CoT v2.0 XML; entity and threat outputs are JSON-schema documented.",
            "What is the licence and runtime footprint? → AGPL-3.0 core; runtime dependencies are numpy and sgp4.",
        ),
        expansion_playbook=(
            "Start with one interface in a local proof-of-concept: CoT export, entity resolution or track fusion.",
            "Once acceptance passes, open a second parallel integration surface with its own interface contract and owner.",
            "Track days to parallel and contract-start growth; do not treat two interfaces in one purchase order as parallel contracts.",
        ),
        disqualifier=(
            "Not for classified networks, operational command-and-control tasking, targeting or covert collection. "
            "Integration work stays on unclassified data and public feeds."
        ),
        fit_signals=("embed", "standards", "offline"),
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
        triggers=(
            "A multi-site or route-monitoring requirement needs hazard, conflict and aviation context behind one API.",
            "An internal alerting workflow needs per-source status instead of a browser-only dashboard.",
            "A due-diligence or continuity team wants reproducible coverage around named coordinates.",
        ),
        evaluation=(
            "Which public feeds are covered? → USGS, NASA EONET, GDACS, NOAA NHC, WHO, GeoConfirmed, GDELT, optional UCDP, ADS-B, OurAirports and FAA NAS.",
            "What happens when one upstream feed fails? → Every source has its own status; the feed degrades partially and returns 502 only if all sources fail.",
            "Can the browser stay free of third-party calls? → All live fetches are server-side and cached in-process for short TTLs.",
        ),
        expansion_playbook=(
            "Land one fixed site and one workflow, such as hazard or aviation monitoring for a named facility.",
            "Add a second site or recurring route as a separate parallel workstream while the first remains live.",
            "Measure time-to-parallel across sites and compare period contract-start growth for the account.",
        ),
        disqualifier=(
            "Not an emergency-alerting or dispatch system, and not for individual tracking or surveillance. "
            "It aggregates public feeds for unclassified site and route context."
        ),
        fit_signals=("live-feeds", "multi-site", "embed"),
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
        triggers=(
            "A course, paper or reproducibility review needs inspectable orbital and fusion code.",
            "A lab wants an offline console and deterministic tests without paid data feeds or API keys.",
        ),
        evaluation=(
            "Does it run offline? → Bundled CelesTrak snapshot, bundled Natural Earth land data and a self-contained console.",
            "Can students inspect the mechanics? → Python propagation, fusion and analysis modules with Vallado reference tests.",
            "What can a lab extend? → Library, HTTP API, CLI and MCP stdio server under AGPL-3.0.",
        ),
        expansion_playbook=(
            "Use the repository as a teaching and reproduction stack; no parallel-contract motion is assumed.",
            "Publish fixes or extensions upstream and cite the version used so results remain reproducible.",
        ),
        disqualifier=(
            "Not a commercial support contract or an operational tasking source, and not for classified networks. "
            "Research use is limited to public data and unclassified experiments."
        ),
        fit_signals=("research", "offline", "embed"),
    ),
)

_BY_ID = {profile.id: profile for profile in ICPS}


@dataclass(frozen=True)
class ICPMatch:
    """One profile's fit against a set of selected buyer signals."""

    profile_id: str
    matched: tuple[str, ...]
    matched_count: int
    coverage: Decimal | None


def match_profiles(signals: list[str] | tuple[str, ...]) -> tuple[ICPMatch, ...]:
    """Rank profiles by matched signal count, then priority and declared order.

    Unknown signals raise ``ValueError``. An empty selection returns every
    profile in declared order with no coverage score.
    """
    if isinstance(signals, (str, bytes)):
        raise TypeError("signals must be a sequence of signal ids")
    selected: list[str] = []
    for signal in signals:
        if not isinstance(signal, str) or signal not in _SIGNAL_IDS:
            raise ValueError(f"unknown buyer signal: {signal!r}")
        if signal not in selected:
            selected.append(signal)
    if not selected:
        return tuple(
            ICPMatch(
                profile_id=profile.id,
                matched=(),
                matched_count=0,
                coverage=None,
            )
            for profile in ICPS
        )
    matches: list[tuple[int, ICPMatch]] = []
    selected_count = Decimal(len(selected))
    for index, profile in enumerate(ICPS):
        matched = tuple(signal for signal in selected if signal in profile.fit_signals)
        match = ICPMatch(
            profile_id=profile.id,
            matched=matched,
            matched_count=len(matched),
            coverage=Decimal(len(matched)) / selected_count,
        )
        matches.append((index, match))
    matches.sort(
        key=lambda item: (
            -item[1].matched_count,
            _PRIORITY_ORDER[_BY_ID[item[1].profile_id].priority],
            item[0],
        )
    )
    return tuple(match for _, match in matches)


def get_icp(icp_id: str) -> ICPProfile | None:
    """Return the registered profile for ``icp_id`` or None for an unknown id."""
    return _BY_ID.get(icp_id)
