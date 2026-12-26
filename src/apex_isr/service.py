"""Core service functions shared by the HTTP API, CLI and MCP server.

Every function in this module is pure with respect to process state: it
takes plain Python/JSON-serialisable values and returns a JSON-serialisable
dict. Validation errors surface as ``ValueError`` (or ``SGP4Error`` for
malformed TLEs) so that adapters can translate them into HTTP 422 or MCP
error results.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from fusion.access import Observer, predict_passes
from fusion.conjunction import (
    OrbitalState,
    analyze_conjunction,
    cdm_to_ccsds,
    cdm_to_dict,
    cdm_to_kvn,
    closest_approach,
    generate_cdm,
)
from fusion.sgp4 import SGP4Error, SGP4Propagator, TLEParser
from isr.cot import DEFAULT_COT_TYPE, track_to_cot
from isr.entity_resolution import (
    EntityObservation,
    EntityResolver,
    EntityType,
    INTSource,
    ResolvedEntity,
)
from isr.threat import AlertGenerator, ThreatAssessor

from . import __version__, live
from .growth import (
    BUYER_SIGNALS,
    GROWTH_MEASURES,
    ICPS,
    PROCUREMENT_CHECKS,
    TRUST_FACTS,
    TRUST_FLOW,
    ContractSpan,
    build_buyer_brief,
    build_evaluation_runbook,
    build_evidence_pack,
    contract_start_composition,
    contract_start_growth,
    growth_report,
    match_profiles,
    parallel_cohorts,
    time_to_parallel_contracts,
)

__all__ = [
    "SGP4Error",
    "analyze_growth",
    "assess_threat",
    "build_brief",
    "build_evidence",
    "build_runbook",
    "conjunction_from_states",
    "format_cot",
    "get_buyers",
    "get_catalog",
    "get_info",
    "live_aviation",
    "live_catalog",
    "live_events",
    "live_hazards",
    "match_buyers",
    "parse_tle",
    "passes",
    "propagate",
    "resolve_entities",
    "screen_tles",
]

_STATIC_DIR = Path(__file__).resolve().parent / "static"


def get_catalog() -> dict[str, Any]:
    """Return the bundled demo TLE catalog (CelesTrak snapshot shipped with the package)."""
    return json.loads((_STATIC_DIR / "catalog.json").read_text(encoding="utf-8"))


def _epoch_ordinal(tle: Any) -> float:
    """Julian-day-like ordinal for a TLE epoch (ordinal of Jan 1 + day-of-year - 1)."""
    year = 1900 + tle.epoch_year if tle.epoch_year >= 57 else 2000 + tle.epoch_year
    return float(date(year, 1, 1).toordinal()) + (float(tle.epoch_day) - 1.0)


def _ordinal_to_iso(ordinal: float) -> str:
    day = math.floor(ordinal)
    naive = datetime.fromordinal(day).replace(tzinfo=timezone.utc)
    return (naive + timedelta(days=ordinal - day)).strftime("%Y-%m-%dT%H:%M:%SZ")

UNITS = {
    "time": "minutes since TLE epoch (or seconds for state-vector inputs)",
    "position": "kilometres for propagation/screening, metres for conjunction state vectors",
    "velocity": "km/s for propagation/screening, m/s for conjunction state vectors",
}


def get_info() -> dict[str, Any]:
    """Return service metadata and an explicit list of capabilities."""
    return {
        "project": "Apex ISR",
        "version": __version__,
        "license": "AGPL-3.0",
        "modules": {
            "fusion": [
                "ekf",
                "adaptive_kalman",
                "sgp4",
                "tle_parser",
                "conjunction",
                "orbital_graph",
                "track",
                "access",
            ],
            "isr": [
                "collection",
                "cross_int",
                "entity_resolution",
                "dissemination",
                "threat",
                "cot",
            ],
            "live": ["catalog", "aviation", "events", "hazards"],
            "growth": ["icp", "measures", "metrics"],
        },
        "capabilities": [
            "TLE parsing and checksum validation (two-line and three-line sets)",
            "SGP4/SDP4 orbital propagation with TEME/ECI/ECEF/geodetic transforms",
            "Ground-station look angles and pass-window prediction above an elevation mask",
            "Conjunction analysis: closest approach, 1D/2D collision probability, CDM",
            "CCSDS 508.0-style CDM KVN rendering with optional epoch timestamps",
            "Cursor-on-Target (CoT) XML event encoding (CoT v2.0, TAK consumers)",
            "Orbital proximity graph analysis",
            "Extended, adaptive, robust and unscented Kalman filtering",
            "Track lifecycle management (M-of-N confirmation, quality scoring)",
            "Cross-INT entity resolution across HUMINT/SIGINT/GEOINT/OSINT/MASINT/CYBINT",
            "Threat scoring, intent inference, behavior patterns and alert generation",
            "Dissemination product generation, priority routing and coalition sharing",
            (
                "Optional live feeds: CelesTrak GP/SATCAT refresh, ADS-B + airports + FAA NAS, "
                "GeoConfirmed + GDELT (+ optional UCDP), USGS + NASA EONET + GDACS + NOAA NHC + WHO"
            ),
            (
                "Buyer-fit registry (ideal customer profiles, buyer-signal ranking), buyer "
                "evaluation briefs, procurement checklist, signal-tailored evaluation "
                "runbook, signal-level evidence pack, trust and data-boundary facts and "
                "buyer contact draft, and contract-growth metrics (time to parallel "
                "contracts with distribution buckets and first-contract cohorts, adoption "
                "milestones including per-cohort thresholds, manual or span-derived "
                "period/compound growth rates, start composition and an additive "
                "start-growth bridge)"
            ),
        ],
        "accuracy": {
            "reference": "Vallado AIAA 2006-6753 tcppver.out (WGS72, TEME)",
            "max_position_error_km": 1.0e-7,
            "max_velocity_error_km_s": 1.0e-9,
        },
        "not_implemented": [
            "Particle filter, IMM, JPDA/MHT/GNN data association",
            "STANAG 4607 formatting",
            "Persistent storage, authentication and multi-tenancy",
        ],
        "units": UNITS,
    }


# ─── Buyer-fit and contract-growth analytics ───────────────────────────────


def get_buyers() -> dict[str, Any]:
    """Return the ICP registry and growth-measure definitions for the console."""
    return {
        "icps": [
            {
                "id": profile.id,
                "name": profile.name,
                "priority": profile.priority,
                "who": profile.who,
                "job": profile.job,
                "pain": profile.pain,
                "proof": list(profile.proof),
                "first_value": profile.first_value,
                "entry": profile.entry,
                "parallel_contracts": profile.parallel_contracts,
                "triggers": list(profile.triggers),
                "evaluation": list(profile.evaluation),
                "expansion_playbook": list(profile.expansion_playbook),
                "disqualifier": profile.disqualifier,
                "fit_signals": list(profile.fit_signals),
            }
            for profile in ICPS
        ],
        "signals": [
            {"id": signal.id, "label": signal.label, "detail": signal.detail}
            for signal in BUYER_SIGNALS
        ],
        "procurement": [
            {"id": check.id, "label": check.label, "detail": check.detail}
            for check in PROCUREMENT_CHECKS
        ],
        "trust": {
            "flows": [
                {"id": step.id, "label": step.label, "detail": step.detail}
                for step in TRUST_FLOW
            ],
            "facts": [
                {
                    "id": fact.id,
                    "topic": fact.topic,
                    "summary": fact.summary,
                    "boundary": fact.boundary,
                }
                for fact in TRUST_FACTS
            ],
        },
        "measures": [
            {
                "id": measure.id,
                "name": measure.name,
                "unit": measure.unit,
                "definition": measure.definition,
                "formula": measure.formula,
                "edge_case": measure.edge_case,
            }
            for measure in GROWTH_MEASURES
        ],
    }


def match_buyers(signals: list[str]) -> dict[str, Any]:
    """Rank ideal-customer profiles against selected buyer signals."""
    matches = match_profiles(signals)
    return {
        "selected_signals": list(dict.fromkeys(signals)),
        "best_profile_id": (
            matches[0].profile_id if signals and matches and matches[0].matched_count else None
        ),
        "matches": [
            {
                "profile_id": match.profile_id,
                "matched": list(match.matched),
                "matched_count": match.matched_count,
                "coverage": _optional_float(match.coverage),
            }
            for match in matches
        ],
    }


def build_brief(profile_id: str, signals: list[str]) -> dict[str, Any]:
    """Build a markdown buyer evaluation brief for one ICP profile."""
    brief = build_buyer_brief(profile_id, signals, version=__version__)
    return {**brief, "coverage": _optional_float(brief["coverage"])}


def build_evidence(signals: list[str]) -> dict[str, Any]:
    """Build signal-level evidence linking buyer claims to shipped artifacts."""
    return dict(build_evidence_pack(signals, version=__version__))


def build_runbook(signals: list[str]) -> dict[str, Any]:
    """Build a signal-tailored evaluation runbook from shipped commands."""
    return dict(build_evaluation_runbook(signals, version=__version__))


def _parse_utc_naive(value: str, field_name: str) -> datetime:
    """Parse an ISO-8601 timestamp, converting offsets to naive UTC."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be an ISO-8601 datetime")
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{field_name}: invalid ISO-8601 datetime") from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _optional_float(value: Any) -> float | None:
    return None if value is None else float(value)


def analyze_growth(
    as_of: str,
    spans: list[dict[str, Any]],
    counts: list[int],
    periods_per_year: int | None = None,
    period: str | None = None,
) -> dict[str, Any]:
    """Compute time-to-parallel-contracts and growth metrics for supplied data.

    Nothing is persisted: the payload is an analyst-supplied portfolio or an
    explicitly illustrative scenario. All arithmetic happens in Decimal inside
    ``apex_isr.growth.metrics``; JSON output uses floats.
    """
    as_of_dt = _parse_utc_naive(as_of, "as_of")
    parsed_spans: list[ContractSpan] = []
    for index, item in enumerate(spans):
        if not isinstance(item, dict):
            raise TypeError(f"spans[{index}] must be an object")
        customer_id = item.get("customer_id")
        contract_id = item.get("contract_id")
        if not isinstance(customer_id, str) or not customer_id.strip():
            raise ValueError(f"spans[{index}].customer_id must be non-empty")
        if not isinstance(contract_id, str) or not contract_id.strip():
            raise ValueError(f"spans[{index}].contract_id must be non-empty")
        started_at = _parse_utc_naive(item.get("started_at"), f"spans[{index}].started_at")
        ended_raw = item.get("ended_at")
        ended_at = (
            _parse_utc_naive(ended_raw, f"spans[{index}].ended_at")
            if ended_raw not in (None, "")
            else None
        )
        parsed_spans.append(
            ContractSpan(
                customer_id=customer_id.strip(),
                contract_id=contract_id.strip(),
                started_at=started_at,
                ended_at=ended_at,
            )
        )

    parallel = time_to_parallel_contracts(parsed_spans, as_of=as_of_dt)
    growth = growth_report(counts, periods_per_year=periods_per_year)
    start_series = (
        contract_start_growth(parsed_spans, as_of=as_of_dt, period=period)
        if period is not None
        else None
    )
    cohort_report = (
        parallel_cohorts(parsed_spans, as_of=as_of_dt, period=period)
        if period is not None
        else None
    )
    composition = (
        contract_start_composition(parsed_spans, as_of=as_of_dt, period=period)
        if period is not None
        else None
    )
    return {
        "as_of": as_of_dt.isoformat(),
        "parallel_contracts": {
            "customers": parallel.customers,
            "reached": parallel.reached,
            "share_reached": _optional_float(parallel.share_reached),
            "median_days": _optional_float(parallel.median_days),
            "p25_days": _optional_float(parallel.p25_days),
            "p75_days": _optional_float(parallel.p75_days),
            "milestones": [
                {
                    "days": milestone.days,
                    "customers": milestone.customers,
                    "share": _optional_float(milestone.share),
                }
                for milestone in parallel.milestones
            ],
            "distribution": [
                {
                    "label": bucket.label,
                    "customers": bucket.customers,
                    "share": _optional_float(bucket.share),
                }
                for bucket in parallel.distribution
            ],
            "entries": [
                {
                    "customer_id": entry.customer_id,
                    "contracts": entry.contracts,
                    "first_started_at": entry.first_started_at.isoformat(),
                    "parallel_at": entry.parallel_at.isoformat() if entry.parallel_at else None,
                    "reached_parallel": entry.parallel_at is not None,
                    "time_to_parallel_days": _optional_float(entry.time_to_parallel_days),
                }
                for entry in parallel.entries
            ],
        },
        "growth": {
            "counts": [int(count) if isinstance(count, int) else float(count) for count in counts],
            "rates": [_optional_float(rate) for rate in growth.rates],
            "latest_rate": _optional_float(growth.latest_rate),
            "compound_rate": _optional_float(growth.compound_rate),
            "annualised_rate": _optional_float(growth.annualised_rate),
            "periods_per_year": periods_per_year,
        },
        "contract_growth": None
        if start_series is None
        else {
            "period": start_series.period,
            "periods_per_year": start_series.periods_per_year,
            "points": [
                {
                    "period_start": point.period_start.isoformat(),
                    "contracts_started": point.contracts_started,
                }
                for point in start_series.points
            ],
            "counts": [point.contracts_started for point in start_series.points],
            "rates": [_optional_float(rate) for rate in start_series.growth.rates],
            "latest_rate": _optional_float(start_series.growth.latest_rate),
            "compound_rate": _optional_float(start_series.growth.compound_rate),
            "annualised_rate": _optional_float(start_series.growth.annualised_rate),
        },
        "cohorts": None
        if cohort_report is None
        else {
            "period": cohort_report.period,
            "cohorts": [
                {
                    "period_start": cohort.period_start.isoformat(),
                    "customers": cohort.customers,
                    "contracts": cohort.contracts,
                    "reached": cohort.reached,
                    "share_reached": _optional_float(cohort.share_reached),
                    "median_days": _optional_float(cohort.median_days),
                    "milestones": [
                        {
                            "days": milestone.days,
                            "customers": milestone.customers,
                            "share": _optional_float(milestone.share),
                        }
                        for milestone in cohort.milestones
                    ],
                }
                for cohort in cohort_report.cohorts
            ],
        },
        "start_composition": None
        if composition is None
        else {
            "period": composition.period,
            "new_starts": composition.new_starts,
            "parallel_starts": composition.parallel_starts,
            "reengaged_starts": composition.reengaged_starts,
            "total_starts": composition.total_starts,
            "parallel_share": _optional_float(composition.parallel_share),
            "points": [
                {
                    "period_start": point.period_start.isoformat(),
                    "new_starts": point.new_starts,
                    "parallel_starts": point.parallel_starts,
                    "reengaged_starts": point.reengaged_starts,
                    "total_starts": point.total_starts,
                    "parallel_share": _optional_float(point.parallel_share),
                }
                for point in composition.points
            ],
            "bridge": None
            if composition.bridge is None
            else {
                "first_period_start": composition.bridge.first_period_start.isoformat(),
                "last_period_start": composition.bridge.last_period_start.isoformat(),
                "first_total_starts": composition.bridge.first_total_starts,
                "last_total_starts": composition.bridge.last_total_starts,
                "delta_starts": composition.bridge.delta_starts,
                "new_delta": composition.bridge.new_delta,
                "parallel_delta": composition.bridge.parallel_delta,
                "reengaged_delta": composition.bridge.reengaged_delta,
                "parallel_share_change": _optional_float(
                    composition.bridge.parallel_share_change
                ),
            },
        },
    }


# ─── TLE parsing and propagation ────────────────────────────────────────────


def parse_tle(line1: str, line2: str) -> dict[str, Any]:
    """Parse a TLE pair and return its orbital elements as a dict."""
    tle = TLEParser.parse(line1, line2)
    period_minutes = 1440.0 / tle.mean_motion if tle.mean_motion else None
    return {
        "satellite_number": tle.satellite_number,
        "classification": tle.classification,
        "international_designator": tle.international_designator,
        "epoch_year": tle.epoch_year,
        "epoch_day": tle.epoch_day,
        "mean_motion_derivative": tle.mean_motion_derivative,
        "mean_motion_sec_derivative": tle.mean_motion_sec_derivative,
        "bstar": tle.bstar,
        "element_number": tle.element_number,
        "inclination_deg": tle.inclination,
        "raan_deg": tle.raan,
        "eccentricity": tle.eccentricity,
        "arg_of_perigee_deg": tle.arg_of_perigee,
        "mean_anomaly_deg": tle.mean_anomaly,
        "mean_motion_rev_per_day": tle.mean_motion,
        "rev_number": tle.rev_number,
        "orbital_period_minutes": period_minutes,
        "is_deep_space": bool(period_minutes is not None and period_minutes >= 225.0),
    }


def propagate(
    line1: str,
    line2: str,
    tsince_minutes: list[float] | None = None,
    geodetic: bool = False,
) -> dict[str, Any]:
    """Propagate a TLE with SGP4/SDP4 at the requested times.

    Returns positions in km and velocities in km/s in the TEME frame. When
    ``geodetic`` is true each state also carries the sub-satellite point
    (``latitude_deg``, ``longitude_deg``, ``altitude_km``).
    """
    times = [float(t) for t in (tsince_minutes if tsince_minutes is not None else [0.0])]
    if not times:
        raise ValueError("tsince_minutes must contain at least one time")
    tle = TLEParser.parse(line1, line2)
    propagator = SGP4Propagator(tle)
    states: list[dict[str, Any]] = []
    for tsince in times:
        position, velocity = propagator.propagate(tsince)
        state: dict[str, Any] = {
            "tsince_minutes": tsince,
            "position_km": [float(v) for v in position],
            "velocity_km_s": [float(v) for v in velocity],
        }
        if geodetic:
            lat_deg, lon_deg, alt_km = propagator.geodetic(tsince)
            state["latitude_deg"] = float(lat_deg)
            state["longitude_deg"] = float(lon_deg)
            state["altitude_km"] = float(alt_km)
        states.append(state)
    return {
        "satellite_number": tle.satellite_number,
        "frame": "TEME",
        "states": states,
    }


def _jd_to_datetime(jd: float) -> datetime:
    """Convert a Julian date to an aware UTC datetime."""
    return datetime.fromtimestamp((jd - 2440587.5) * 86400.0, tz=timezone.utc)


def _iso_utc(moment: datetime) -> str:
    """Format an aware datetime as ISO-8601 UTC with a trailing ``Z``."""
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_utc_instant(value: str) -> datetime:
    """Parse an ISO-8601 instant, assuming UTC when no offset is present."""
    text = value.strip()
    if not text:
        raise ValueError("start_utc must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text)
    except ValueError as exc:
        raise ValueError(f"start_utc must be an ISO-8601 timestamp (got {value!r})") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def passes(
    line1: str,
    line2: str,
    observer: dict[str, Any],
    start_utc: str | None = None,
    window_minutes: float = 1440.0,
    min_elevation_deg: float = 10.0,
    step_seconds: float = 30.0,
) -> dict[str, Any]:
    """Predict visibility windows of one object over a ground station.

    Returns complete passes (rise and set both inside the window) with UTC
    timestamps, maximum elevation, azimuths and slant range at closest approach.
    """
    tle = TLEParser.parse(line1, line2)
    propagator = SGP4Propagator(tle)
    try:
        station = Observer(
            latitude_deg=float(observer["latitude_deg"]),
            longitude_deg=float(observer["longitude_deg"]),
            altitude_km=float(observer.get("altitude_km", 0.0)),
        )
    except (KeyError, TypeError) as exc:
        raise ValueError("observer requires latitude_deg and longitude_deg") from exc

    epoch = _jd_to_datetime(propagator.epoch_julian_date)
    start = epoch if start_utc is None else _parse_utc_instant(start_utc)
    start_tsince = (start - epoch).total_seconds() / 60.0
    windows = predict_passes(
        propagator,
        station,
        start_tsince=start_tsince,
        window_minutes=float(window_minutes),
        min_elevation_deg=float(min_elevation_deg),
        step_seconds=float(step_seconds),
    )

    entries: list[dict[str, Any]] = []
    for window in windows:
        entries.append(
            {
                "aos_utc": _iso_utc(epoch + timedelta(minutes=window.aos_tsince)),
                "tca_utc": _iso_utc(epoch + timedelta(minutes=window.tca_tsince)),
                "los_utc": _iso_utc(epoch + timedelta(minutes=window.los_tsince)),
                "duration_seconds": round(window.duration_seconds, 3),
                "max_elevation_deg": round(window.max_elevation_deg, 3),
                "aos_azimuth_deg": round(window.aos_azimuth_deg, 2),
                "tca_azimuth_deg": round(window.tca_azimuth_deg, 2),
                "los_azimuth_deg": round(window.los_azimuth_deg, 2),
                "tca_range_km": round(window.tca_range_km, 2),
            }
        )
    return {
        "satellite_number": tle.satellite_number,
        "observer": {
            "latitude_deg": station.latitude_deg,
            "longitude_deg": station.longitude_deg,
            "altitude_km": station.altitude_km,
        },
        "start_utc": _iso_utc(start),
        "window_minutes": float(window_minutes),
        "min_elevation_deg": float(min_elevation_deg),
        "step_seconds": float(step_seconds),
        "count": len(entries),
        "next_pass_utc": entries[0]["aos_utc"] if entries else None,
        "passes": entries,
    }


# ─── Conjunction analysis ───────────────────────────────────────────────────


def _state_from_dict(payload: dict[str, Any]) -> OrbitalState:
    position = np.asarray(payload["position"], dtype=float)
    velocity = np.asarray(payload["velocity"], dtype=float)
    if position.shape != (3,) or velocity.shape != (3,):
        raise ValueError("position and velocity must each have 3 components")
    covariance = payload.get("covariance")
    if covariance is not None:
        covariance = np.asarray(covariance, dtype=float)
        if covariance.shape != (3, 3):
            raise ValueError("covariance must be a 3x3 matrix")
    return OrbitalState(
        position=position,
        velocity=velocity,
        covariance=covariance,
        epoch=float(payload.get("epoch", 0.0)),
        object_id=str(payload.get("object_id", "")),
    )


def conjunction_from_states(
    object1: dict[str, Any],
    object2: dict[str, Any],
    hard_body_radius: float = 0.0,
) -> dict[str, Any]:
    """Run conjunction analysis on two ECI state vectors (metres, m/s)."""
    state1 = _state_from_dict(object1)
    state2 = _state_from_dict(object2)
    result = analyze_conjunction(state1, state2, hard_body_radius=float(hard_body_radius))
    cdm = generate_cdm(state1, state2, result)
    relative_speed = float(np.linalg.norm(state1.velocity - state2.velocity))
    return {
        "tca_seconds": float(result.tca),
        "miss_distance_m": float(result.miss_distance),
        "miss_distance_km": float(result.miss_distance) / 1000.0,
        "collision_probability": result.collision_probability,
        "hard_body_radius_m": float(result.hard_body_radius),
        "r1_at_tca_m": [float(v) for v in result.r1_at_tca],
        "r2_at_tca_m": [float(v) for v in result.r2_at_tca],
        "cdm": cdm_to_dict(cdm),
        "cdm_ccsds": cdm_to_ccsds(cdm),
        "cdm_kvn": cdm_to_kvn(
            cdm,
            relative_speed=relative_speed,
            object1_velocity=[float(v) for v in state1.velocity],
            object2_velocity=[float(v) for v in state2.velocity],
        ),
    }


def format_cot(
    uid: str,
    lat: float,
    lon: float,
    hae: float = 0.0,
    *,
    cot_type: str = DEFAULT_COT_TYPE,
    time: str | None = None,
    stale_seconds: float = 120.0,
    how: str = "m-g",
    ce: float = 9999999.0,
    le: float = 9999999.0,
    callsign: str | None = None,
    speed: float | None = None,
    course: float | None = None,
    remarks: str | None = None,
) -> dict[str, Any]:
    """Encode a track as a Cursor-on-Target (CoT) event XML document."""
    xml = track_to_cot(
        uid,
        lat,
        lon,
        hae,
        cot_type=cot_type,
        time=time,
        stale_seconds=stale_seconds,
        how=how,
        ce=ce,
        le=le,
        callsign=callsign,
        speed=speed,
        course=course,
        remarks=remarks,
    )
    return {"uid": uid, "cot_type": cot_type, "cot_xml": xml}


def screen_tles(
    tles: list[dict[str, str]],
    window_minutes: float = 1440.0,
    step_minutes: float = 10.0,
    threshold_km: float = 10.0,
    hard_body_radius: float = 0.0,
) -> dict[str, Any]:
    """Screen a TLE catalog pairwise for close approaches over a time window.

    Sampling is uniform in ``step_minutes`` from the reference epoch (the latest
    element-set epoch in the catalog). Every object is propagated to that common
    epoch with its epoch offset applied, so states compared at the same sample
    belong to the same instant even when the TLEs were issued at different times.
    Each reported event is refined with the linear closest-approach solution at
    the best sample. Results are sorted by miss distance, ascending.
    """
    if len(tles) < 2:
        raise ValueError("at least two TLEs are required for screening")
    if step_minutes <= 0 or window_minutes <= 0:
        raise ValueError("window_minutes and step_minutes must be positive")
    if threshold_km <= 0:
        raise ValueError("threshold_km must be positive")

    parsed_entries: list[tuple[int, SGP4Propagator, float, Any]] = []
    for entry in tles:
        parsed = TLEParser.parse(entry["line1"], entry["line2"])
        parsed_entries.append(
            (parsed.satellite_number, SGP4Propagator(parsed), _epoch_ordinal(parsed), parsed)
        )

    reference_sat, _reference_prop, reference_epoch, reference_tle = max(parsed_entries, key=lambda item: item[2])
    del reference_sat
    objects: list[tuple[int, SGP4Propagator, float]] = [
        (sat, prop, (reference_epoch - epoch) * 1440.0) for sat, prop, epoch, _tle in parsed_entries
    ]
    reference_year = (
        1900 + reference_tle.epoch_year if reference_tle.epoch_year >= 57 else 2000 + reference_tle.epoch_year
    )

    times: list[float] = []
    t = 0.0
    while t <= window_minutes + 1e-9:
        times.append(t)
        t += step_minutes

    positions: list[list[np.ndarray]] = []
    velocities: list[list[np.ndarray]] = []
    for _satnum, prop, offset_minutes in objects:
        pos_list: list[np.ndarray] = []
        vel_list: list[np.ndarray] = []
        for tsince in times:
            try:
                position, velocity = prop.propagate(tsince + offset_minutes)
                pos_list.append(np.asarray(position, dtype=float))
                vel_list.append(np.asarray(velocity, dtype=float))
            except SGP4Error:
                pos_list.append(np.full(3, np.nan))
                vel_list.append(np.full(3, np.nan))
        positions.append(pos_list)
        velocities.append(vel_list)

    events: list[dict[str, Any]] = []
    pair_count = 0
    count = len(objects)
    for i in range(count):
        sat_i = objects[i][0]
        for j in range(i + 1, count):
            sat_j = objects[j][0]
            pair_count += 1
            best_k = -1
            best_dist = float("inf")
            for k in range(len(times)):
                if np.isnan(positions[i][k]).any() or np.isnan(positions[j][k]).any():
                    continue
                distance = float(np.linalg.norm(positions[i][k] - positions[j][k]))
                if distance < best_dist:
                    best_dist = distance
                    best_k = k
            if best_k < 0 or best_dist > threshold_km:
                continue
            p1_m = positions[i][best_k] * 1000.0
            v1_m = velocities[i][best_k] * 1000.0
            p2_m = positions[j][best_k] * 1000.0
            v2_m = velocities[j][best_k] * 1000.0
            tca_rel_s, miss_m, r1, r2 = closest_approach(p1_m, v1_m, p2_m, v2_m, t0=0.0)
            events.append(
                {
                    "object1": sat_i,
                    "object2": sat_j,
                    "sample_tca_minutes": times[best_k],
                    "tca_minutes": times[best_k] + tca_rel_s / 60.0,
                    "miss_distance_km": miss_m / 1000.0,
                    "miss_distance_m": miss_m,
                    "r1_at_tca_km": [float(v) / 1000.0 for v in r1],
                    "r2_at_tca_km": [float(v) / 1000.0 for v in r2],
                    "hard_body_radius_m": float(hard_body_radius),
                }
            )

    events.sort(key=lambda event: event["miss_distance_km"])
    return {
        "objects_screened": count,
        "pairs_screened": pair_count,
        "samples_per_object": len(times),
        "window_minutes": float(window_minutes),
        "step_minutes": float(step_minutes),
        "threshold_km": float(threshold_km),
        "reference_epoch_year": int(reference_year),
        "reference_epoch_day": float(reference_tle.epoch_day),
        "reference_epoch_utc": _ordinal_to_iso(reference_epoch),
        "conjunction_events": events,
    }


# ─── Threat assessment ──────────────────────────────────────────────────────


def assess_threat(
    track: dict[str, Any],
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assess a single track's threat level and produce an alert."""
    assessor = ThreatAssessor()
    score = assessor.assess(dict(track), dict(context or {}))
    alert = AlertGenerator().generate(score)
    return {
        "track_id": score.track_id,
        "level": score.level.name,
        "level_value": int(score.level),
        "score": float(score.score),
        "intent": score.intent.value,
        "behavior_pattern": score.behavior_pattern.value,
        "confidence": float(score.confidence),
        "indicators": list(score.indicators),
        "timestamp": float(score.timestamp),
        "alert": {
            "alert_id": alert.alert_id,
            "level": alert.level.name,
            "message": alert.message,
            "recommended_action": alert.recommended_action,
            "timestamp": float(alert.timestamp),
        },
    }


# ─── Cross-INT entity resolution ────────────────────────────────────────────


def resolve_entities(observations: list[dict[str, Any]]) -> dict[str, Any]:
    """Resolve a batch of multi-INT observations into entities."""
    if not observations:
        raise ValueError("at least one observation is required")

    resolver = EntityResolver()
    entities: list[ResolvedEntity] = []

    for raw in observations:
        if not raw.get("name"):
            raise ValueError("every observation needs a non-empty 'name'")
        try:
            source = INTSource(raw["source"])
            entity_type = EntityType(raw["entity_type"])
        except ValueError as exc:
            raise ValueError(
                f"unknown source/entity_type in observation: {exc}"
            ) from exc
        location = raw.get("location")
        observation = EntityObservation(
            source=source,
            entity_type=entity_type,
            name=str(raw["name"]),
            aliases=tuple(raw.get("aliases") or ()),
            attributes=dict(raw.get("attributes") or {}),
            location=tuple(location) if location is not None else None,
            reliability=raw.get("reliability"),
        )
        resolved = resolver.resolve(observation, entities)
        if resolved not in entities:
            entities.append(resolved)

    return {
        "entity_count": len(entities),
        "entities": [
            {
                "entity_id": entity.entity_id,
                "entity_type": entity.entity_type.value,
                "names": sorted(entity.names),
                "aliases": sorted(entity.aliases),
                "attributes": {
                    key: sorted(values)
                    for key, values in sorted(entity.attributes.items())
                },
                "observation_count": len(entity.observations),
                "sources": sorted({obs.source.value for obs in entity.observations}),
                "confidence": float(resolver.confidence(entity)),
            }
            for entity in entities
        ],
    }


# ─── Optional live feeds ────────────────────────────────────────────────────


def live_catalog() -> dict[str, Any]:
    """Refresh the bundled catalog objects from live CelesTrak GP groups + SATCAT."""
    return live.build_live_catalog(get_catalog())


def live_aviation(lat: float = 30.0444, lon: float = 31.2357, radius_nm: float = 250.0) -> dict[str, Any]:
    """Live ADS-B aircraft, nearby airports and FAA NAS advisories around a point."""
    return live.get_aviation(lat, lon, radius_nm)


def live_events(limit: int = 20) -> dict[str, Any]:
    """Live conflict metadata (GeoConfirmed), headlines (GDELT) and optional UCDP events."""
    return live.get_events(limit)


def live_hazards(limit: int = 25) -> dict[str, Any]:
    """Live hazards from USGS, NASA EONET, GDACS, NOAA NHC and WHO."""
    return live.get_hazards(limit)
