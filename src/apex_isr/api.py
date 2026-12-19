"""FastAPI application for Apex ISR.

Run with::

    uvicorn apex_isr.api:app --host 127.0.0.1 --port 8000

or ``apex-isr serve``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from fusion.sgp4 import SGP4Error

from . import __version__, service
from .landing import render_index
from .schemas import (
    ConjunctionIn,
    CoTIn,
    PassesIn,
    PropagateIn,
    ResolveIn,
    ScreenIn,
    ThreatIn,
    TLEIn,
)

app = FastAPI(
    title="Apex ISR API",
    version=__version__,
    description=(
        "HTTP surface for the Apex ISR toolkit: TLE parsing, SGP4 propagation, "
        "conjunction screening, threat assessment and cross-INT entity resolution."
    ),
)

_VALIDATION_ERRORS = (ValueError, KeyError, TypeError, SGP4Error)

_STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/assets", StaticFiles(directory=str(_STATIC_DIR)), name="assets")


def _run(function: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
    """Call a service function, mapping validation errors to HTTP 422."""
    try:
        return function(*args, **kwargs)
    except _VALIDATION_ERRORS as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def index() -> str:
    """Single-page console (orbital picture, catalog, conjunctions, threat, entities, CoT, API)."""
    return render_index(service.get_info())


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok", "service": "apex-isr", "version": __version__}


@app.get("/v1/info")
def info() -> dict[str, Any]:
    """Service metadata and capabilities."""
    return service.get_info()


@app.get("/v1/catalog")
def catalog() -> dict[str, Any]:
    """Bundled demo TLE catalog (CelesTrak snapshot shipped with the package)."""
    return service.get_catalog()


@app.post("/v1/tle/parse")
def parse_tle(payload: TLEIn) -> dict[str, Any]:
    """Parse and validate a TLE pair."""
    return _run(service.parse_tle, payload.line1, payload.line2)


@app.post("/v1/propagate")
def propagate(payload: PropagateIn) -> dict[str, Any]:
    """Propagate a TLE with SGP4/SDP4."""
    return _run(service.propagate, payload.line1, payload.line2, payload.tsince_minutes, geodetic=payload.geodetic)


@app.post("/v1/passes")
def passes_endpoint(payload: PassesIn) -> dict[str, Any]:
    """Predict visibility windows of a satellite over a ground station."""
    return _run(
        service.passes,
        payload.line1,
        payload.line2,
        payload.observer.model_dump(),
        payload.start_utc,
        payload.window_minutes,
        payload.min_elevation_deg,
        payload.step_seconds,
    )


@app.post("/v1/conjunction")
def conjunction(payload: ConjunctionIn) -> dict[str, Any]:
    """Analyse a conjunction between two ECI state vectors."""
    return _run(
        service.conjunction_from_states,
        payload.object1.model_dump(),
        payload.object2.model_dump(),
        payload.hard_body_radius,
    )


@app.post("/v1/screen")
def screen(payload: ScreenIn) -> dict[str, Any]:
    """Screen a TLE catalog pairwise for close approaches."""
    return _run(
        service.screen_tles,
        [item.model_dump() for item in payload.tles],
        payload.window_minutes,
        payload.step_minutes,
        payload.threshold_km,
        payload.hard_body_radius,
    )


@app.post("/v1/threat/assess")
def threat_assess(payload: ThreatIn) -> dict[str, Any]:
    """Assess the threat level of a track."""
    return _run(service.assess_threat, payload.track, payload.context)


@app.post("/v1/entities/resolve")
def entities_resolve(payload: ResolveIn) -> dict[str, Any]:
    """Resolve multi-INT observations into entities."""
    return _run(
        service.resolve_entities,
        [observation.model_dump() for observation in payload.observations],
    )


@app.post("/v1/format/cot")
def format_cot(payload: CoTIn) -> dict[str, Any]:
    """Encode a track as a Cursor-on-Target (CoT) v2.0 XML event."""
    return _run(service.format_cot, **payload.model_dump())
