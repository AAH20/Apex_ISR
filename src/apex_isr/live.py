"""Optional live feeds for Apex ISR.

Core orbital analysis stays offline and deterministic. These helpers fetch public
sources over HTTPS only when a live endpoint is called, cache successful
responses in-process for short TTLs, and report per-source failures explicitly
so partial outages degrade gracefully instead of failing an entire panel.
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any
from xml.etree import ElementTree

from fusion.sgp4 import SGP4Error, SGP4Propagator, TLEParser

__all__ = [
    "LiveFeedError",
    "build_live_catalog",
    "clear_cache",
    "fetch_celestrak_group",
    "get_aviation",
    "get_events",
    "get_hazards",
    "normalize_nhc",
]

USER_AGENT = "ApexISR/0.6 (https://github.com/AAH20/Apex_ISR; aah@a2zsoc.com)"
CELESTRAK_GROUPS = ("stations", "weather", "gps-ops", "galileo", "science", "tdrss", "geo")
LIVE_GROUPS = CELESTRAK_GROUPS
CELESTRAK_GP_URL = "https://celestrak.org/NORAD/elements/gp.php?GROUP={group}&FORMAT=tle"
CELESTRAK_SATCAT_URL = "https://celestrak.org/satcat/records.php?GROUP={group}&FORMAT=json"
ADSB_POINT_URL = "https://api.adsb.lol/v2/point/{lat:.4f}/{lon:.4f}/{radius}"
OURAIRPORTS_CSV_URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
FAA_NAS_URL = "https://nasstatus.faa.gov/api/airport-status-information"
USGS_QUAKES_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
NASA_EONET_URL = "https://eonet.gsfc.nasa.gov/api/v3/events?status=open&limit=50"
GDACS_URL = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH?eventlist=EQ,TC,FL,WF,DR,VO&limit=50"
NOAA_NHC_URL = "https://www.nhc.noaa.gov/CurrentStorms.json"
WHO_DON_URL = "https://www.who.int/api/news/diseaseoutbreaknews?$top=10&$orderby=PublicationDate%20desc"
GEOCONFIRMED_CONFLICTS_URL = "https://geoconfirmed.org/api/Conflict"
GDELT_DOC_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
UCDP_GED_URL = "https://ucdpapi.pcr.uu.se/api/gedevents/26.1"

SOURCE_ERRORS = (
    OSError,
    ValueError,
    KeyError,
    TypeError,
    TimeoutError,
    urllib.error.URLError,
    ElementTree.ParseError,
    csv.Error,
)
_CACHE: dict[str, tuple[float, Any]] = {}


class LiveFeedError(RuntimeError):
    """Raised when every upstream source of a live feed is unavailable."""


def clear_cache() -> None:
    """Clear the in-process live-feed cache (used by tests and manual refresh)."""
    _CACHE.clear()


def _cached(key: str, ttl: float, loader: Callable[[], Any]) -> Any:
    now = time.monotonic()
    hit = _CACHE.get(key)
    if hit is not None and hit[0] > now:
        return hit[1]
    value = loader()
    _CACHE[key] = (now + ttl, value)
    return value


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def http_get(
    url: str,
    timeout: float = 15.0,
    max_bytes: int = 8_000_000,
    headers: dict[str, str] | None = None,
) -> bytes:
    """Fetch a URL with a descriptive User-Agent and a hard byte cap."""
    request_headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, headers=request_headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return bytes(response.read(max_bytes))


def _http_json(url: str, timeout: float = 15.0, headers: dict[str, str] | None = None) -> Any:
    return json.loads(http_get(url, timeout=timeout, headers=headers).decode("utf-8", "replace"))


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _int_or_float(value: Any) -> int | float | None:
    number = _number(value)
    if number is None:
        return None
    return int(number) if number.is_integer() else number


def _parse_coord(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    sign = 1.0
    if text[-1].upper() in {"N", "S", "E", "W"}:
        if text[-1].upper() in {"S", "W"}:
            sign = -1.0
        text = text[:-1]
    number = _number(text)
    return None if number is None else sign * number


def _iso_from_ms(milliseconds: Any) -> str | None:
    number = _number(milliseconds)
    if number is None:
        return None
    moment = datetime.fromtimestamp(number / 1000.0, tz=timezone.utc).replace(microsecond=0)
    return moment.isoformat().replace("+00:00", "Z")


def _as_utc_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text if text.endswith("Z") else f"{text}Z"


# ── CelesTrak live catalog refresh ──────────────────────────────────────────


def _parse_tle_group(text: str, group: str) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    pending_name: str | None = None
    pending_line1: str | None = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line:
            continue
        if line.startswith("1 ") and len(line) >= 69:
            pending_line1 = line[:69]
            continue
        if line.startswith("2 ") and len(line) >= 69 and pending_line1:
            try:
                tle = TLEParser.parse(pending_line1, line[:69])
            except (SGP4Error, ValueError, TypeError):
                pending_name = None
                pending_line1 = None
                continue
            entries.append(
                {
                    "id": str(tle.satellite_number),
                    "name": pending_name or f"NORAD {tle.satellite_number}",
                    "line1": pending_line1,
                    "line2": line[:69],
                    "group": group,
                }
            )
            pending_name = None
            pending_line1 = None
            continue
        pending_name = line.strip()
        pending_line1 = None
    return entries


def fetch_celestrak_group(group: str) -> list[dict[str, str]]:
    """Fetch one whitelisted CelesTrak GP group as three-line TLEs."""
    if group not in CELESTRAK_GROUPS:
        raise ValueError(f"Unknown CelesTrak group: {group!r}")
    text = http_get(
        CELESTRAK_GP_URL.format(group=group), timeout=20.0, headers={"Accept": "text/plain"}
    ).decode("utf-8", "replace")
    return _parse_tle_group(text, group)


def _fetch_satcat_group(group: str) -> dict[str, dict[str, Any]]:
    records = _http_json(CELESTRAK_SATCAT_URL.format(group=group), timeout=20.0)
    if not isinstance(records, list):
        return {}
    mapped: dict[str, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict) or record.get("NORAD_CAT_ID") is None:
            continue
        mapped[str(record["NORAD_CAT_ID"])] = record
    return mapped


def _tle_epoch_utc(tle: Any) -> datetime:
    year = int(tle.epoch_year)
    year += 2000 if year < 57 else 1900
    return (datetime(year, 1, 1, tzinfo=timezone.utc) + timedelta(days=float(tle.epoch_day) - 1)).replace(
        microsecond=0
    )


def _regime_for_period(period_minutes: float | None) -> str:
    if period_minutes is None:
        return "LEO"
    if period_minutes < 225.0:
        return "LEO"
    if period_minutes < 1200.0:
        return "MEO"
    return "GEO"


def _iso_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _build_live_catalog(snapshot: dict[str, Any]) -> dict[str, Any]:
    groups = list(CELESTRAK_GROUPS)
    sources: list[dict[str, Any]] = []
    live_entries: dict[str, dict[str, str]] = {}

    def fetch_group(group: str) -> tuple[str, list[dict[str, str]], str | None]:
        try:
            return group, fetch_celestrak_group(group), None
        except SOURCE_ERRORS as exc:
            return group, [], f"{type(exc).__name__}: {exc}"

    with ThreadPoolExecutor(max_workers=len(groups)) as pool:
        group_results = list(pool.map(fetch_group, groups))

    any_group_ok = False
    for group, entries, error in group_results:
        if error is None:
            any_group_ok = True
            for entry in entries:
                live_entries.setdefault(entry["id"], entry)
        sources.append(
            {
                "id": f"CelesTrak GP/{group}",
                "ok": error is None,
                "count": len(entries),
                "error": error,
            }
        )
    if not any_group_ok:
        errors = "; ".join(error for _, _, error in group_results if error)
        raise LiveFeedError(f"CelesTrak live catalog refresh failed for every group: {errors[:300]}")

    satcat: dict[str, dict[str, Any]] = {}
    satcat_errors: list[str] = []

    def fetch_satcat(group: str) -> tuple[dict[str, dict[str, Any]], str | None]:
        try:
            return _fetch_satcat_group(group), None
        except SOURCE_ERRORS as exc:
            return {}, f"{group}: {type(exc).__name__}: {exc}"

    with ThreadPoolExecutor(max_workers=len(groups)) as pool:
        for records, error in pool.map(fetch_satcat, groups):
            if error:
                satcat_errors.append(error)
            else:
                for key, record in records.items():
                    satcat.setdefault(key, record)
    sources.append(
        {
            "id": "CelesTrak SATCAT",
            "ok": not satcat_errors,
            "count": len(satcat),
            "error": "; ".join(satcat_errors)[:300] or None,
        }
    )

    objects: list[dict[str, Any]] = []
    fallback_ids: list[str] = []
    for snap_obj in snapshot.get("objects", []):
        object_id = str(snap_obj["id"])
        entry = live_entries.get(object_id)
        if entry is None:
            fallback_ids.append(object_id)
            objects.append(dict(snap_obj))
            continue
        tle = TLEParser.parse(entry["line1"], entry["line2"])
        propagator = SGP4Propagator(tle)
        period = 1440.0 / float(tle.mean_motion) if float(tle.mean_motion) else None
        apogee, perigee = propagator.get_apogee_perigee()
        epoch = _tle_epoch_utc(tle)
        cat = satcat.get(object_id, {})
        obj = dict(snap_obj)
        obj.update(
            {
                "id": object_id,
                "name": entry["name"] or snap_obj.get("name") or f"NORAD {object_id}",
                "line1": entry["line1"],
                "line2": entry["line2"],
                "regime": _regime_for_period(period),
                "inclination_deg": float(tle.inclination),
                "eccentricity": float(tle.eccentricity),
                "mean_motion_rev_per_day": float(tle.mean_motion),
                "period_minutes": round(period, 2) if period is not None else None,
                "apogee_km": round(float(apogee), 1),
                "perigee_km": round(float(perigee), 1),
                "epoch_utc": _iso_utc(epoch),
                "epoch_day": float(tle.epoch_day),
                "owner": cat.get("OWNER") or snap_obj.get("owner"),
                "object_type": cat.get("OBJECT_TYPE") or snap_obj.get("object_type"),
                "launch_date": cat.get("LAUNCH_DATE") or snap_obj.get("launch_date"),
            }
        )
        if not obj.get("category"):
            obj["category"] = entry["group"]
        objects.append(obj)

    epochs = sorted(obj.get("epoch_utc", "") for obj in objects if obj.get("epoch_utc"))
    return {
        "source": "CelesTrak GP (live)",
        "fetched_utc": _utc_now(),
        "note": (
            "Live refresh from CelesTrak GP groups (stations, weather, gps-ops, galileo, science, tdrss, geo) "
            "with SATCAT metadata merged when available; snapshot objects used as fallback."
        ),
        "live": True,
        "count": len(objects),
        "epoch_start_utc": epochs[0] if epochs else snapshot.get("epoch_start_utc"),
        "epoch_end_utc": epochs[-1] if epochs else snapshot.get("epoch_end_utc"),
        "fallback_ids": fallback_ids,
        "objects": objects,
        "sources": sources,
    }


def build_live_catalog(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Refresh the snapshot's objects from live CelesTrak GP groups plus SATCAT."""
    return _cached("live_catalog", 300.0, lambda: _build_live_catalog(snapshot))


# ── Aviation: adsb.lol + OurAirports + FAA NAS ──────────────────────────────


def _validate_aviation_args(lat: float, lon: float, radius_nm: float) -> tuple[float, float, float]:
    latitude = float(lat)
    longitude = float(lon)
    radius = float(radius_nm)
    if not all(math.isfinite(v) for v in (latitude, longitude, radius)):
        raise ValueError("lat, lon and radius_nm must be finite numbers")
    if not -90.0 <= latitude <= 90.0:
        raise ValueError("lat must be within [-90, 90]")
    if not -180.0 <= longitude <= 180.0:
        raise ValueError("lon must be within [-180, 180]")
    if not 0.0 < radius <= 250.0:
        raise ValueError("radius_nm must be within (0, 250]")
    return latitude, longitude, radius


def _fetch_adsb(lat: float, lon: float, radius_nm: float) -> list[dict[str, Any]]:
    radius_text = str(int(radius_nm)) if float(radius_nm).is_integer() else f"{radius_nm:g}"
    payload = _http_json(ADSB_POINT_URL.format(lat=lat, lon=lon, radius=radius_text), timeout=12.0)
    raw_aircraft = payload.get("ac") if isinstance(payload, dict) else None
    aircraft: list[dict[str, Any]] = []
    for item in raw_aircraft or []:
        if not isinstance(item, dict):
            continue
        slat = _number(item.get("lat"))
        slon = _number(item.get("lon"))
        if slat is None or slon is None:
            continue
        emergency_raw = str(item.get("emergency") or "").strip().lower()
        aircraft.append(
            {
                "hex": str(item.get("hex") or ""),
                "callsign": str(item.get("flight") or "").strip() or None,
                "registration": item.get("r") or None,
                "type": item.get("t") or None,
                "altitude_ft": _int_or_float(item.get("alt_baro")),
                "ground_speed_kts": _int_or_float(item.get("gs")),
                "track_deg": _int_or_float(item.get("track")),
                "latitude": slat,
                "longitude": slon,
                "squawk": item.get("squawk") or None,
                "emergency": None if emergency_raw in {"", "none"} else emergency_raw,
                "military": bool(int(_number(item.get("dbFlags")) or 0) & 1),
                "category": item.get("category") or None,
                "seen_s": _int_or_float(item.get("seen")),
            }
        )
    return aircraft


def _load_airport_index() -> list[tuple[str, str, str, float, float, str, str, str]]:
    raw = http_get(OURAIRPORTS_CSV_URL, timeout=30.0, max_bytes=30_000_000).decode("utf-8-sig", "replace")
    reader = csv.DictReader(io.StringIO(raw))
    airports: list[tuple[str, str, str, float, float, str, str, str]] = []
    for row in reader:
        kind = str(row.get("type") or "")
        if not kind or kind == "closed":
            continue
        lat = _number(row.get("latitude_deg"))
        lon = _number(row.get("longitude_deg"))
        if lat is None or lon is None:
            continue
        airports.append(
            (
                str(row.get("ident") or ""),
                str(row.get("name") or ""),
                kind,
                lat,
                lon,
                str(row.get("iso_country") or ""),
                str(row.get("municipality") or ""),
                str(row.get("iata_code") or ""),
            )
        )
    if not airports:
        raise LiveFeedError("OurAirports CSV returned no usable rows")
    return airports


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * radius * math.asin(min(1.0, math.sqrt(a)))


def _nearest_airports(lat: float, lon: float, radius_nm: float, limit: int = 8) -> list[dict[str, Any]]:
    index = _cached("airports_index", 86_400.0, _load_airport_index)
    radius_km = radius_nm * 1.852
    candidates: list[tuple[float, tuple[str, str, str, float, float, str, str, str]]] = []
    for airport in index:
        distance = _haversine_km(lat, lon, airport[3], airport[4])
        if distance <= radius_km:
            candidates.append((distance, airport))
    candidates.sort(key=lambda pair: pair[0])
    nearest: list[dict[str, Any]] = []
    for distance, (ident, name, kind, alat, alon, country, municipality, iata) in candidates[:limit]:
        nearest.append(
            {
                "ident": ident,
                "name": name,
                "type": kind,
                "iata": iata or None,
                "country": country or None,
                "municipality": municipality or None,
                "latitude": alat,
                "longitude": alon,
                "distance_km": round(distance, 1),
            }
        )
    return nearest


def _parse_faa_nas(xml_bytes: bytes) -> dict[str, Any]:
    root = ElementTree.fromstring(xml_bytes)
    advisories: list[dict[str, Any]] = []
    for delay in root.findall("Delay_type"):
        category = (delay.findtext("Name") or "FAA advisory").strip()
        for container in delay:
            if not container.tag.endswith("_List"):
                continue
            for item in container:
                fields: dict[str, str] = {}
                for child in item.iter():
                    if child is item or len(child) > 0:
                        continue
                    text = (child.text or "").strip()
                    if text:
                        fields.setdefault(child.tag, text)
                subject = (
                    fields.get("ARPT")
                    or fields.get("CTL_Element")
                    or fields.get("Airport")
                    or fields.get("Name")
                    or ""
                )
                advisories.append(
                    {
                        "category": category,
                        "subject": subject,
                        "reason": fields.get("Reason") or fields.get("Reason_Text") or None,
                        "start": fields.get("Start")
                        or fields.get("FCA_StartDateTime")
                        or fields.get("AFP_StartTime")
                        or None,
                        "end": fields.get("Reopen")
                        or fields.get("FCA_EndDateTime")
                        or fields.get("AFP_EndTime")
                        or None,
                        "delay": fields.get("Avg") or fields.get("Max") or fields.get("Min") or None,
                    }
                )
    return {
        "updated_utc": (root.findtext("Update_Time") or "").strip() or None,
        "advisories": advisories[:40],
    }


def _attempt(source_id: str, loader: Callable[[], Any]) -> tuple[dict[str, Any], Any]:
    """Run one source loader and return a status record plus its value."""
    try:
        value = loader()
        count = len(value) if isinstance(value, list) else None
        return {"id": source_id, "ok": True, "count": count, "error": None}, value
    except SOURCE_ERRORS as exc:
        return {"id": source_id, "ok": False, "count": 0, "error": f"{type(exc).__name__}: {exc}"}, None


def _load_aviation(lat: float, lon: float, radius_nm: float) -> dict[str, Any]:
    def load_adsb() -> list[dict[str, Any]]:
        return _fetch_adsb(lat, lon, radius_nm)

    def load_airports() -> list[dict[str, Any]]:
        return _nearest_airports(lat, lon, radius_nm)

    def load_faa() -> dict[str, Any]:
        return _parse_faa_nas(http_get(FAA_NAS_URL, timeout=15.0, max_bytes=2_000_000))

    with ThreadPoolExecutor(max_workers=3) as pool:
        adsb_future = pool.submit(_attempt, "adsb.lol", load_adsb)
        airports_future = pool.submit(_attempt, "OurAirports", load_airports)
        faa_future = pool.submit(_attempt, "FAA NAS", load_faa)
        adsb_status, aircraft_value = adsb_future.result()
        airports_status, airports_value = airports_future.result()
        faa_status, faa_value = faa_future.result()

    aircraft = aircraft_value or []
    airports = airports_value or []
    fa_nas = faa_value if isinstance(faa_value, dict) else {"updated_utc": None, "advisories": []}
    if faa_status["ok"]:
        faa_status["count"] = len(fa_nas.get("advisories", []))
    sources = [adsb_status, airports_status, faa_status]
    if not any(item["ok"] for item in sources):
        errors = "; ".join(f"{item['id']}: {item['error']}" for item in sources)
        raise LiveFeedError(f"All aviation sources failed: {errors[:300]}")
    return {
        "fetched_utc": _utc_now(),
        "center": {"latitude_deg": lat, "longitude_deg": lon},
        "radius_nm": radius_nm,
        "aircraft": aircraft,
        "airports": airports,
        "fa_nas": fa_nas,
        "sources": sources,
    }


def get_aviation(lat: float = 30.0444, lon: float = 31.2357, radius_nm: float = 250.0) -> dict[str, Any]:
    """Live ADS-B aircraft plus nearby airports and US NAS advisories around a point."""
    latitude, longitude, radius = _validate_aviation_args(lat, lon, radius_nm)
    cache_key = f"aviation:{latitude:.4f}:{longitude:.4f}:{radius:.1f}"
    return _cached(cache_key, 30.0, lambda: _load_aviation(latitude, longitude, radius))


# ── Hazards: USGS, EONET, GDACS, NHC, WHO ───────────────────────────────────


def normalize_usgs(payload: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    """Normalize USGS GeoJSON earthquakes, newest first."""
    events: list[dict[str, Any]] = []
    for feature in payload.get("features") or []:
        if not isinstance(feature, dict):
            continue
        props = feature.get("properties") if isinstance(feature.get("properties"), dict) else {}
        coords = (feature.get("geometry") or {}).get("coordinates") or []
        if len(coords) < 2:
            continue
        lon = _number(coords[0])
        lat = _number(coords[1])
        if lat is None or lon is None:
            continue
        magnitude = _number(props.get("mag"))
        place = str(props.get("place") or "unknown location")
        events.append(
            {
                "source": "USGS",
                "kind": "earthquake",
                "title": f"M{magnitude:.1f} earthquake · {place}" if magnitude is not None else f"Earthquake · {place}",
                "severity": f"M{magnitude:.1f}" if magnitude is not None else None,
                "magnitude": magnitude,
                "depth_km": _number(coords[2]) if len(coords) > 2 else None,
                "time_utc": _iso_from_ms(props.get("time")),
                "latitude": lat,
                "longitude": lon,
                "url": props.get("url"),
                "_sort": _number(props.get("time")) or 0.0,
            }
        )
    events.sort(key=lambda item: item["_sort"], reverse=True)
    for item in events:
        item.pop("_sort", None)
    return events[:limit]


def normalize_eonet(payload: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    """Normalize NASA EONET events."""
    events: list[dict[str, Any]] = []
    for item in payload.get("events") or []:
        if not isinstance(item, dict):
            continue
        categories = item.get("categories") if isinstance(item.get("categories"), list) else []
        category = categories[0] if categories and isinstance(categories[0], dict) else {}
        geometries = item.get("geometry") if isinstance(item.get("geometry"), list) else []
        geometry = geometries[-1] if geometries and isinstance(geometries[-1], dict) else {}
        lat = lon = None
        coords = geometry.get("coordinates")
        if geometry.get("type") == "Point" and isinstance(coords, list) and len(coords) >= 2:
            lon, lat = _number(coords[0]), _number(coords[1])
        events.append(
            {
                "source": "NASA EONET",
                "kind": str(category.get("id") or "natural-event"),
                "title": str(item.get("title") or "Natural event"),
                "severity": None,
                "time_utc": _as_utc_text(geometry.get("date")),
                "latitude": lat,
                "longitude": lon,
                "url": item.get("link"),
            }
        )
    return events[:limit]


_GDACS_KINDS = {
    "EQ": "earthquake",
    "TC": "tropical-cyclone",
    "FL": "flood",
    "WF": "wildfire",
    "DR": "drought",
    "VO": "volcano",
}


def normalize_gdacs(payload: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    """Normalize GDACS disaster alerts."""
    alerts: list[dict[str, Any]] = []
    for feature in payload.get("features") or []:
        if not isinstance(feature, dict):
            continue
        props = feature.get("properties") if isinstance(feature.get("properties"), dict) else {}
        geometry = feature.get("geometry") if isinstance(feature.get("geometry"), dict) else {}
        coords = geometry.get("coordinates") if geometry.get("type") == "Point" else None
        lat = lon = None
        if isinstance(coords, list) and len(coords) >= 2:
            lon, lat = _number(coords[0]), _number(coords[1])
        urls = props.get("url") if isinstance(props.get("url"), dict) else {}
        date_text = props.get("datemodified") or props.get("fromdate") or props.get("todate")
        alerts.append(
            {
                "source": "GDACS",
                "kind": _GDACS_KINDS.get(str(props.get("eventtype") or ""), "disaster"),
                "title": str(props.get("name") or props.get("eventname") or "GDACS alert"),
                "severity": props.get("alertlevel") or None,
                "time_utc": _as_utc_text(date_text),
                "latitude": lat,
                "longitude": lon,
                "url": urls.get("report") or urls.get("details"),
                "_sort": str(date_text or ""),
            }
        )
    alerts.sort(key=lambda item: item["_sort"], reverse=True)
    for item in alerts:
        item.pop("_sort", None)
    return alerts[:limit]


def normalize_nhc(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize NOAA NHC / CPHC active storms."""
    storms: list[dict[str, Any]] = []
    for storm in payload.get("activeStorms") or []:
        if not isinstance(storm, dict):
            continue
        name = str(storm.get("name") or "Unnamed storm")
        classification = str(storm.get("classification") or "")
        advisories = storm.get("publicAdvisory") if isinstance(storm.get("publicAdvisory"), dict) else {}
        storms.append(
            {
                "source": "NOAA NHC",
                "kind": "tropical-cyclone",
                "title": f"{name} · {classification}" if classification else name,
                "severity": classification or None,
                "intensity_kt": _int_or_float(storm.get("intensity")),
                "pressure_hpa": _int_or_float(storm.get("pressure")),
                "time_utc": _as_utc_text(
                    advisories.get("issuanceTime") or storm.get("lastUpdate") or storm.get("issuanceTime")
                ),
                "latitude": _parse_coord(storm.get("latitude")),
                "longitude": _parse_coord(storm.get("longitude")),
                "url": "https://www.nhc.noaa.gov/",
            }
        )
    return storms


def normalize_who(payload: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    """Normalize WHO Disease Outbreak News items."""
    items = [item for item in (payload.get("value") or []) if isinstance(item, dict)]
    items.sort(key=lambda item: str(item.get("PublicationDate") or ""), reverse=True)
    outbreaks: list[dict[str, Any]] = []
    for item in items[:limit]:
        url_name = item.get("UrlName")
        url = (
            f"https://www.who.int/emergencies/disease-outbreak-news/item/{url_name}"
            if url_name
            else item.get("ItemDefaultUrl")
        )
        outbreaks.append(
            {
                "source": "WHO",
                "kind": "outbreak",
                "title": str(item.get("Title") or item.get("OverrideTitle") or "Disease Outbreak News"),
                "severity": None,
                "time_utc": _as_utc_text(item.get("PublicationDate")),
                "latitude": None,
                "longitude": None,
                "url": url,
                "summary": item.get("Summary"),
            }
        )
    return outbreaks


def _load_hazards(limit: int) -> dict[str, Any]:
    jobs: list[tuple[str, Callable[[], Any], Callable[[Any], list[dict[str, Any]]]]] = [
        ("USGS", lambda: _http_json(USGS_QUAKES_URL, timeout=12.0), lambda payload: normalize_usgs(payload, limit)),
        ("NASA EONET", lambda: _http_json(NASA_EONET_URL, timeout=12.0), lambda payload: normalize_eonet(payload, limit)),
        ("GDACS", lambda: _http_json(GDACS_URL, timeout=15.0), lambda payload: normalize_gdacs(payload, limit)),
        ("NOAA NHC", lambda: _http_json(NOAA_NHC_URL, timeout=12.0), normalize_nhc),
        (
            "WHO",
            lambda: _http_json(WHO_DON_URL, timeout=12.0),
            lambda payload: normalize_who(payload, min(limit, 10)),
        ),
    ]

    def run(job: tuple[str, Callable[[], Any], Callable[[Any], list[dict[str, Any]]]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        source_id, loader, normalizer = job
        try:
            items = normalizer(loader())
            return {"id": source_id, "ok": True, "count": len(items), "error": None}, items
        except SOURCE_ERRORS as exc:
            return {"id": source_id, "ok": False, "count": 0, "error": f"{type(exc).__name__}: {exc}"}, []

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        outputs = list(pool.map(run, jobs))
    by_id = {status["id"]: (status, items) for status, items in outputs}
    sources = [status for status, _ in outputs]
    if not any(item["ok"] for item in sources):
        errors = "; ".join(f"{item['id']}: {item['error']}" for item in sources)
        raise LiveFeedError(f"All hazard sources failed: {errors[:300]}")
    return {
        "fetched_utc": _utc_now(),
        "earthquakes": by_id["USGS"][1],
        "natural_events": by_id["NASA EONET"][1],
        "disasters": by_id["GDACS"][1],
        "tropical_cyclones": by_id["NOAA NHC"][1],
        "outbreaks": by_id["WHO"][1],
        "sources": sources,
    }


def get_hazards(limit: int = 25) -> dict[str, Any]:
    """Combined live hazards from USGS, NASA EONET, GDACS, NOAA NHC and WHO."""
    try:
        count = int(limit)
    except (TypeError, ValueError) as exc:
        raise ValueError("limit must be an integer between 1 and 100") from exc
    if not 1 <= count <= 100:
        raise ValueError("limit must be between 1 and 100")
    return _cached(f"hazards:{count}", 120.0, lambda: _load_hazards(count))


# ── Events: GeoConfirmed + GDELT (+ optional UCDP) ──────────────────────────


def normalize_conflicts(payload: Any) -> list[dict[str, Any]]:
    """Normalize GeoConfirmed conflict metadata."""
    conflicts: list[dict[str, Any]] = []
    for conflict in payload if isinstance(payload, list) else []:
        if not isinstance(conflict, dict):
            continue
        conflicts.append(
            {
                "source": "GeoConfirmed",
                "name": str(conflict.get("name") or conflict.get("shortName") or "Conflict"),
                "short_name": conflict.get("shortName"),
                "code": conflict.get("code"),
                "start_date": conflict.get("startDate"),
                "has_frontline": bool(conflict.get("hasFrontline")),
                "latitude": _number(conflict.get("latitude")),
                "longitude": _number(conflict.get("longitude")),
            }
        )
    return conflicts


def normalize_gdelt(payload: Any, limit: int) -> list[dict[str, Any]]:
    """Normalize GDELT DOC 2.0 article list results."""
    news: list[dict[str, Any]] = []
    articles = payload.get("articles") if isinstance(payload, dict) else None
    for article in articles if isinstance(articles, list) else []:
        if not isinstance(article, dict):
            continue
        published = str(article.get("seendate") or "")
        time_text = None
        if len(published) == 16:
            try:
                moment = datetime.strptime(published, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
                time_text = _iso_utc(moment)
            except ValueError:
                time_text = None
        news.append(
            {
                "source": "GDELT",
                "kind": "news",
                "title": str(article.get("title") or "Untitled"),
                "url": article.get("url"),
                "domain": article.get("domain"),
                "language": article.get("language"),
                "country": article.get("sourcecountry"),
                "time_utc": time_text,
            }
        )
    return news[:limit]


def normalize_ucdp(payload: Any, limit: int) -> list[dict[str, Any]]:
    """Normalize UCDP GED API events."""
    events: list[dict[str, Any]] = []
    rows = payload.get("Result") if isinstance(payload, dict) else None
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        side_a = row.get("side_a") or "Unknown"
        side_b = row.get("side_b") or "Unknown"
        country = row.get("country") or "Unknown"
        start = str(row.get("date_start") or "")
        time_text = f"{start}T00:00:00Z" if len(start) == 10 else _as_utc_text(start)
        events.append(
            {
                "source": "UCDP",
                "kind": "conflict-event",
                "title": f"{side_a} vs {side_b} · {country}",
                "time_utc": time_text,
                "latitude": _number(row.get("latitude")),
                "longitude": _number(row.get("longitude")),
                "deaths_civilians": _int_or_float(row.get("deaths_civilians")),
            }
        )
    return events[:limit]


def _fetch_gdelt(limit: int) -> list[dict[str, Any]]:
    query = urllib.parse.quote("(conflict OR protest OR military)", safe="()")
    url = (
        f"{GDELT_DOC_URL}?query={query}&mode=ArtList&maxrecords={limit}"
        "&format=json&timespan=24h&sort=hybridrel"
    )
    payload = _http_json(url, timeout=10.0)
    return normalize_gdelt(payload, limit)


def _load_events(limit: int) -> dict[str, Any]:
    token = os.environ.get("UCDP_ACCESS_TOKEN")

    def load_conflicts() -> list[dict[str, Any]]:
        return normalize_conflicts(_http_json(GEOCONFIRMED_CONFLICTS_URL, timeout=12.0))

    def load_news() -> list[dict[str, Any]]:
        return _fetch_gdelt(limit)

    def load_ucdp() -> list[dict[str, Any]]:
        payload = _http_json(
            f"{UCDP_GED_URL}?pagesize={limit}&page=0",
            timeout=15.0,
            headers={"x-ucdp-access-token": token or "", "Accept": "application/json"},
        )
        return normalize_ucdp(payload, limit)

    with ThreadPoolExecutor(max_workers=3) as pool:
        conflict_future = pool.submit(_attempt, "GeoConfirmed", load_conflicts)
        news_future = pool.submit(_attempt, "GDELT", load_news)
        ucdp_future = pool.submit(_attempt, "UCDP", load_ucdp) if token else None
        conflict_status, conflicts_value = conflict_future.result()
        news_status, news_value = news_future.result()
        if ucdp_future is not None:
            ucdp_status, ucdp_value = ucdp_future.result()
            ucdp_status["skipped"] = False
        else:
            ucdp_status = {
                "id": "UCDP",
                "ok": True,
                "skipped": True,
                "count": 0,
                "error": "UCDP_ACCESS_TOKEN not set",
            }
            ucdp_value = []

    conflicts = conflicts_value or []
    news = news_value or []
    ucdp_events = ucdp_value or []
    sources = [conflict_status, news_status, ucdp_status]
    geo_ok = bool(conflict_status["ok"])
    gdelt_ok = bool(news_status["ok"])
    ucdp_ok = bool(ucdp_status["ok"] and not ucdp_status.get("skipped"))
    if not (geo_ok or gdelt_ok or ucdp_ok):
        errors = "; ".join(f"{item['id']}: {item['error']}" for item in sources if not item["ok"])
        raise LiveFeedError(f"All event sources failed: {errors[:300]}")
    return {
        "fetched_utc": _utc_now(),
        "conflicts": conflicts,
        "news": news,
        "ucdp_events": ucdp_events,
        "sources": sources,
    }


def get_events(limit: int = 20) -> dict[str, Any]:
    """Live conflict metadata (GeoConfirmed), headlines (GDELT), optional UCDP events."""
    try:
        count = int(limit)
    except (TypeError, ValueError) as exc:
        raise ValueError("limit must be an integer between 1 and 50") from exc
    if not 1 <= count <= 50:
        raise ValueError("limit must be between 1 and 50")
    return _cached(f"events:{count}", 300.0, lambda: _load_events(count))
