"""Core service functions shared by the HTTP API, CLI and MCP server.

Every function in this module is pure with respect to process state: it
takes plain Python/JSON-serialisable values and returns a JSON-serialisable
dict. Validation errors surface as ``ValueError`` (or ``SGP4Error`` for
malformed TLEs) so that adapters can translate them into HTTP 422 or MCP
error results.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from fusion.conjunction import (
    OrbitalState,
    analyze_conjunction,
    cdm_to_ccsds,
    cdm_to_dict,
    closest_approach,
    generate_cdm,
)
from fusion.sgp4 import SGP4Error, SGP4Propagator, TLEParser
from isr.entity_resolution import (
    EntityObservation,
    EntityResolver,
    EntityType,
    INTSource,
    ResolvedEntity,
)
from isr.threat import AlertGenerator, ThreatAssessor

from . import __version__

__all__ = [
    "SGP4Error",
    "assess_threat",
    "conjunction_from_states",
    "get_info",
    "parse_tle",
    "propagate",
    "resolve_entities",
    "screen_tles",
]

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
            ],
            "isr": [
                "collection",
                "cross_int",
                "entity_resolution",
                "dissemination",
                "threat",
            ],
        },
        "capabilities": [
            "TLE parsing and checksum validation (two-line and three-line sets)",
            "SGP4/SDP4 orbital propagation with TEME/ECI/ECEF/geodetic transforms",
            "Conjunction analysis: closest approach, 1D/2D collision probability, CDM",
            "Orbital proximity graph analysis",
            "Extended, adaptive, robust and unscented Kalman filtering",
            "Track lifecycle management (M-of-N confirmation, quality scoring)",
            "Cross-INT entity resolution across HUMINT/SIGINT/GEOINT/OSINT/MASINT/CYBINT",
            "Threat scoring, intent inference, behavior patterns and alert generation",
            "Dissemination product generation, priority routing and coalition sharing",
        ],
        "not_implemented": [
            "Particle filter, IMM, JPDA/MHT/GNN data association",
            "STANAG 4607 and Cursor-on-Target (CoT) formatting",
            "Persistent storage, authentication and multi-tenancy",
        ],
        "units": UNITS,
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
) -> dict[str, Any]:
    """Propagate a TLE with SGP4/SDP4 at the requested times.

    Returns positions in km and velocities in km/s in the TEME frame.
    """
    times = [float(t) for t in (tsince_minutes if tsince_minutes is not None else [0.0])]
    if not times:
        raise ValueError("tsince_minutes must contain at least one time")
    tle = TLEParser.parse(line1, line2)
    propagator = SGP4Propagator(tle)
    states: list[dict[str, Any]] = []
    for tsince in times:
        position, velocity = propagator.propagate(tsince)
        states.append(
            {
                "tsince_minutes": tsince,
                "position_km": [float(v) for v in position],
                "velocity_km_s": [float(v) for v in velocity],
            }
        )
    return {
        "satellite_number": tle.satellite_number,
        "frame": "TEME",
        "states": states,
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
    }


def screen_tles(
    tles: list[dict[str, str]],
    window_minutes: float = 1440.0,
    step_minutes: float = 10.0,
    threshold_km: float = 10.0,
    hard_body_radius: float = 0.0,
) -> dict[str, Any]:
    """Screen a TLE catalog pairwise for close approaches over a time window.

    Sampling is uniform in ``step_minutes`` from the TLE epoch. Each
    reported event is refined with the linear closest-approach solution
    at the best sample. Results are sorted by miss distance, ascending.
    """
    if len(tles) < 2:
        raise ValueError("at least two TLEs are required for screening")
    if step_minutes <= 0 or window_minutes <= 0:
        raise ValueError("window_minutes and step_minutes must be positive")
    if threshold_km <= 0:
        raise ValueError("threshold_km must be positive")

    objects: list[tuple[int, SGP4Propagator]] = []
    for entry in tles:
        parsed = TLEParser.parse(entry["line1"], entry["line2"])
        objects.append((parsed.satellite_number, SGP4Propagator(parsed)))

    times: list[float] = []
    t = 0.0
    while t <= window_minutes + 1e-9:
        times.append(t)
        t += step_minutes

    positions: list[list[np.ndarray]] = []
    velocities: list[list[np.ndarray]] = []
    for _satnum, prop in objects:
        pos_list: list[np.ndarray] = []
        vel_list: list[np.ndarray] = []
        for tsince in times:
            try:
                position, velocity = prop.propagate(tsince)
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
