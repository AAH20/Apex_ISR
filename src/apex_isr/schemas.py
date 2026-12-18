"""Pydantic request schemas for the Apex ISR HTTP API."""

from __future__ import annotations

from typing import Any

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
