"""FastAPI application for Apex ISR.

Run with::

    uvicorn apex_isr.api:app --host 127.0.0.1 --port 8000

or ``apex-isr serve``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from fusion.sgp4 import SGP4Error

from . import __version__, service
from .landing import render_index
from .live import LiveFeedError
from .schemas import (
    BuyerBriefIn,
    BuyerEvidenceIn,
    BuyerMatchIn,
    BuyerRunbookIn,
    ConjunctionIn,
    CoTIn,
    GrowthAnalyzeIn,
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


def _live_call(function: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
    """Call a live-feed service function, mapping validation to 422 and outages to 502."""
    try:
        return function(*args, **kwargs)
    except LiveFeedError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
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


@app.get("/v1/buyers")
def buyers() -> dict[str, Any]:
    """Ideal customer profiles, buyer signals and growth-measure definitions."""
    return service.get_buyers()


@app.post("/v1/buyers/match")
def buyers_match(payload: BuyerMatchIn) -> dict[str, Any]:
    """Rank ideal customer profiles against selected buyer signals."""
    return _run(service.match_buyers, payload.signals)


@app.post("/v1/buyers/brief")
def buyers_brief(payload: BuyerBriefIn) -> dict[str, Any]:
    """Build a markdown buyer evaluation brief for one profile."""
    return _run(service.build_brief, payload.profile_id, payload.signals)


@app.post("/v1/buyers/runbook")
def buyers_runbook(payload: BuyerRunbookIn) -> dict[str, Any]:
    """Build a signal-tailored evaluation runbook."""
    return _run(service.build_runbook, payload.signals)


@app.post("/v1/buyers/evidence")
def buyers_evidence(payload: BuyerEvidenceIn) -> dict[str, Any]:
    """Return signal-level evidence tied to shipped artifacts and checks."""
    return _run(service.build_evidence, payload.signals)


@app.post("/v1/growth/analyze")
def growth_analyze(payload: GrowthAnalyzeIn) -> dict[str, Any]:
    """Compute time-to-parallel-contracts and growth rates for supplied spans/counts."""
    spans = [span.model_dump() for span in payload.spans]
    return _run(
        service.analyze_growth,
        payload.as_of,
        spans,
        payload.counts,
        payload.periods_per_year,
        payload.period,
    )


@app.get("/v1/catalog")
def catalog() -> dict[str, Any]:
    """Bundled demo TLE catalog (CelesTrak snapshot shipped with the package)."""
    return service.get_catalog()


@app.get("/v1/catalog/live")
def catalog_live() -> dict[str, Any]:
    """Refresh the catalog objects from live CelesTrak GP groups + SATCAT metadata."""
    return _live_call(service.live_catalog)


@app.get("/v1/live/hazards")
def live_hazards(limit: int = Query(25, ge=1, le=100)) -> dict[str, Any]:
    """Live hazards: USGS earthquakes, NASA EONET, GDACS, NOAA NHC, WHO outbreaks."""
    return _live_call(service.live_hazards, limit)


@app.get("/v1/live/events")
def live_events(limit: int = Query(20, ge=1, le=50)) -> dict[str, Any]:
    """Live events: GeoConfirmed conflicts, GDELT headlines, optional UCDP (token)."""
    return _live_call(service.live_events, limit)


@app.get("/v1/live/aviation")
def live_aviation(
    lat: float = Query(30.0444, ge=-90.0, le=90.0),
    lon: float = Query(31.2357, ge=-180.0, le=180.0),
    radius_nm: float = Query(250.0, gt=0.0, le=250.0),
) -> dict[str, Any]:
    """Live ADS-B aircraft (adsb.lol), nearby airports (OurAirports) and FAA NAS status."""
    return _live_call(service.live_aviation, lat, lon, radius_nm)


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
