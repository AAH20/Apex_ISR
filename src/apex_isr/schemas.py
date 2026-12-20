"""Pydantic request schemas for the Apex ISR HTTP API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from isr.entity_resolution import EntityType, INTSource


class TLEIn(BaseModel):
    """A two-line element set."""

    line1: str = Field(description="TLE line 1 (69 characters, starts with '1 ')")
    line2: str = Field(description="TLE line 2 (69 characters, starts with '2 ')")


class PropagateIn(TLEIn):
    """SGP4 propagation request."""

    tsince_minutes: list[float] = Field(
        default_factory=lambda: [0.0],
        max_length=10000,
        description="Times since TLE epoch in minutes.",
    )
    geodetic: bool = Field(
        default=False,
        description="Also return the sub-satellite point: latitude_deg, longitude_deg, altitude_km.",
    )


class ObserverIn(BaseModel):
    """Ground station for pass prediction (WGS-72 geodetic)."""

    latitude_deg: float = Field(ge=-90.0, le=90.0, description="Observer latitude in degrees")
    longitude_deg: float = Field(ge=-180.0, le=180.0, description="Observer longitude in degrees")
    altitude_km: float = Field(default=0.0, ge=-0.5, le=10.0, description="Observer altitude in km")


class PassesIn(TLEIn):
    """Ground-station pass prediction request."""

    observer: ObserverIn
    start_utc: str | None = Field(
        default=None, description="Window start (ISO-8601 UTC); defaults to the TLE epoch"
    )
    window_minutes: float = Field(default=1440.0, gt=0.0, le=10080.0, description="Window length (minutes)")
    min_elevation_deg: float = Field(default=10.0, ge=0.0, le=90.0, description="Elevation mask (degrees)")
    step_seconds: float = Field(default=30.0, gt=0.0, le=600.0, description="Sampling step (seconds)")


class StateIn(BaseModel):
    """ECI state vector (metres, m/s)."""

    position: list[float] = Field(min_length=3, max_length=3, description="ECI position (m)")
    velocity: list[float] = Field(min_length=3, max_length=3, description="ECI velocity (m/s)")
    covariance: list[list[float]] | None = Field(
        default=None, description="Optional 3x3 position covariance (m^2)"
    )
    epoch: float = Field(default=0.0, description="Epoch time in seconds")
    object_id: str = Field(default="", description="Object identifier")


class ConjunctionIn(BaseModel):
    """Conjunction analysis of two state vectors."""

    object1: StateIn
    object2: StateIn
    hard_body_radius: float = Field(default=0.0, ge=0.0, description="Combined hard-body radius (m)")


class ScreenIn(BaseModel):
    """Pairwise TLE screening request."""

    tles: list[TLEIn] = Field(min_length=2, max_length=200, description="Catalog of TLEs")
    window_minutes: float = Field(default=1440.0, gt=0.0, description="Screening horizon (minutes)")
    step_minutes: float = Field(default=10.0, gt=0.0, description="Time step (minutes)")
    threshold_km: float = Field(default=10.0, gt=0.0, description="Report pairs closer than this (km)")
    hard_body_radius: float = Field(default=0.0, ge=0.0, description="Combined hard-body radius (m)")


class ThreatIn(BaseModel):
    """Threat assessment request."""

    track: dict[str, Any] = Field(description="Track attributes: position, velocity, altitude, status, hits, history")
    context: dict[str, Any] = Field(default_factory=dict, description="Assessment context: asset_position, asset_radius")


class ObservationIn(BaseModel):
    """A single multi-INT entity observation."""

    source: INTSource
    entity_type: EntityType
    name: str = Field(min_length=1)
    aliases: list[str] = Field(default_factory=list)
    attributes: dict[str, Any] = Field(default_factory=dict)
    location: tuple[float, float] | None = Field(
        default=None, description="Optional (latitude, longitude) in degrees"
    )
    reliability: float | None = Field(default=None, ge=0.0, le=1.0)


class ResolveIn(BaseModel):
    """Cross-INT entity resolution request."""

    observations: list[ObservationIn] = Field(min_length=1)


class CoTIn(BaseModel):
    """Cursor-on-Target (CoT) event encoding request."""

    uid: str = Field(min_length=1, description="Unique event identifier")
    lat: float = Field(ge=-90.0, le=90.0, description="Latitude in degrees")
    lon: float = Field(ge=-180.0, le=180.0, description="Longitude in degrees")
    hae: float = Field(default=0.0, description="Height above ellipsoid (m)")
    cot_type: str = Field(default="a-u-G", description="CoT type code")
    time: str | None = Field(default=None, description="ISO-8601 event time (default: now UTC)")
    stale_seconds: float = Field(default=120.0, ge=0.0, description="Seconds until the event is stale")
    callsign: str | None = Field(default=None, description="Contact callsign")
    speed: float | None = Field(default=None, description="Speed in m/s")
    course: float | None = Field(default=None, description="Course in degrees")
    remarks: str | None = Field(default=None, description="Free-text remarks")


class ContractSpanIn(BaseModel):
    """One contract window for growth analysis (UTC ISO-8601 timestamps)."""

    customer_id: str = Field(min_length=1, description="Customer identifier")
    contract_id: str = Field(min_length=1, description="Contract identifier")
    started_at: str = Field(description="Contract start (ISO-8601; naive or offset)")
    ended_at: str | None = Field(
        default=None,
        description="Contract end (ISO-8601); null means active through as_of",
    )


class BuyerMatchIn(BaseModel):
    """Request to rank ideal-customer profiles by selected buyer signals."""

    signals: list[str] = Field(
        default_factory=list,
        max_length=20,
        description="Buyer signal ids from GET /v1/buyers",
    )


class BuyerBriefIn(BaseModel):
    """Request for a deterministic markdown buyer evaluation brief."""

    profile_id: str = Field(min_length=1, max_length=80, description="ICP profile id")
    signals: list[str] = Field(
        default_factory=list,
        max_length=20,
        description="Optional buyer signal ids used for fit context",
    )


class BuyerEvidenceIn(BaseModel):
    """Request for signal-level evidence behind buyer claims."""

    signals: list[str] = Field(
        default_factory=list,
        max_length=20,
        description="Buyer signal ids; empty returns every registry item",
    )


class BuyerRunbookIn(BaseModel):
    """Request for a signal-tailored evaluation runbook."""

    signals: list[str] = Field(
        default_factory=list,
        max_length=20,
        description="Buyer signal ids from GET /v1/buyers",
    )


class GrowthAnalyzeIn(BaseModel):
    """Request for time-to-parallel-contracts and growth-rate metrics."""

    as_of: str = Field(description="As-of date (ISO-8601; naive or offset)")
    spans: list[ContractSpanIn] = Field(
        default_factory=list,
        max_length=500,
        description="Contract spans grouped by customer_id",
    )
    counts: list[int] = Field(
        default_factory=list,
        max_length=120,
        description="Non-negative period counts, e.g. active contracts per year",
    )
    periods_per_year: int | None = Field(
        default=None,
        ge=1,
        le=365,
        description="Optional periods per year used to annualise the compound rate",
    )
    period: Literal["month", "quarter", "year"] | None = Field(
        default=None,
        description="Optional calendar period for deriving contract-start growth from spans",
    )
