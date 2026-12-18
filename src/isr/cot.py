"""Cursor-on-Target (CoT) XML encoding for situational-awareness tracks.

CoT is the XML event format consumed by TAK-family situational-awareness
clients (ATAK/WinTAK, TAK Server). This module encodes a track as a CoT
event v2.0 document; it does not implement a TAK transport or server.

Event structure (v2.0)::

    <event version="2.0" uid="..." type="..." time="..." start="..."
           stale="..." how="...">
      <point lat="..." lon="..." hae="..." ce="..." le="..."/>
      <detail>
        <contact callsign="..."/>
        <track speed="..." course="..."/>
        <remarks>...</remarks>
      </detail>
    </event>

Timestamps are UTC ISO-8601 with millisecond precision (``...Z``).
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape, quoteattr

COT_VERSION = "2.0"
DEFAULT_COT_TYPE = "a-u-G"  # atom, unknown, Ground track

__all__ = ["COT_VERSION", "DEFAULT_COT_TYPE", "track_to_cot"]


def _as_utc(value: datetime | str | None) -> datetime:
    """Coerce a datetime / ISO-8601 string / None into an aware UTC datetime."""
    if value is None:
        return datetime.now(timezone.utc)
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            value = datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError(f"Invalid ISO-8601 time: {value!r}") from exc
    if not isinstance(value, datetime):
        raise ValueError("time must be a datetime, an ISO-8601 string, or None")
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _format_cot_time(value: datetime) -> str:
    """Format a datetime as a CoT UTC timestamp with millisecond precision."""
    utc = value.astimezone(timezone.utc)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def _finite(name: str, value: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def track_to_cot(
    uid: str,
    lat: float,
    lon: float,
    hae: float = 0.0,
    *,
    cot_type: str = DEFAULT_COT_TYPE,
    time: datetime | str | None = None,
    stale_seconds: float = 120.0,
    how: str = "m-g",
    ce: float = 9999999.0,
    le: float = 9999999.0,
    callsign: str | None = None,
    speed: float | None = None,
    course: float | None = None,
    remarks: str | None = None,
) -> str:
    """Encode one track as a Cursor-on-Target event XML document (v2.0).

    Args:
        uid: Unique event identifier.
        lat: Latitude in degrees, [-90, 90].
        lon: Longitude in degrees, [-180, 180].
        hae: Height above ellipsoid in metres.
        cot_type: CoT type code (default ``a-u-G``: atom, unknown, Ground).
        time: Event time as a datetime or ISO-8601 string (default: now UTC).
        stale_seconds: Seconds after ``time`` when the event becomes stale.
        how: CoT how code (default ``m-g``: machine, GPS).
        ce: Circular error in metres (default: unknown).
        le: Linear error in metres (default: unknown).
        callsign: Optional contact callsign.
        speed: Optional speed in m/s (emitted as a ``<track>`` element).
        course: Optional course in degrees (emitted as a ``<track>`` element).
        remarks: Optional free-text remarks.

    Returns:
        A CoT event XML string.

    Raises:
        ValueError: If any argument is out of range or non-finite.
    """
    if not isinstance(uid, str) or not uid.strip():
        raise ValueError("uid is required")
    lat_f = _finite("lat", lat)
    lon_f = _finite("lon", lon)
    if not -90.0 <= lat_f <= 90.0:
        raise ValueError("lat must be within [-90, 90]")
    if not -180.0 <= lon_f <= 180.0:
        raise ValueError("lon must be within [-180, 180]")
    hae_f = _finite("hae", hae)
    ce_f = _finite("ce", ce)
    le_f = _finite("le", le)
    if ce_f < 0.0 or le_f < 0.0:
        raise ValueError("ce and le must be non-negative")
    stale_f = _finite("stale_seconds", stale_seconds)
    if stale_f < 0.0:
        raise ValueError("stale_seconds must be non-negative")

    when = _as_utc(time)
    stale = when + timedelta(seconds=stale_f)
    time_str = _format_cot_time(when)
    stale_str = _format_cot_time(stale)

    detail: list[str] = []
    if callsign:
        detail.append(f"    <contact callsign={quoteattr(str(callsign))}/>")
    if speed is not None or course is not None:
        attributes: list[str] = []
        if speed is not None:
            attributes.append(f'speed="{_finite("speed", speed):.3f}"')
        if course is not None:
            attributes.append(f'course="{_finite("course", course):.3f}"')
        detail.append("    <track " + " ".join(attributes) + "/>")
    if remarks is not None:
        detail.append(f"    <remarks>{escape(str(remarks))}</remarks>")

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<event version="{COT_VERSION}" uid={quoteattr(uid)} '
            f"type={quoteattr(str(cot_type))} time=\"{time_str}\" "
            f'start="{time_str}" stale="{stale_str}" how={quoteattr(str(how))}>'
        ),
        (
            f'  <point lat="{lat_f:.6f}" lon="{lon_f:.6f}" hae="{hae_f:.1f}" '
            f'ce="{ce_f:.1f}" le="{le_f:.1f}"/>'
        ),
    ]
    if detail:
        lines.append("  <detail>")
        lines.extend(detail)
        lines.append("  </detail>")
    lines.append("</event>")
    return "\n".join(lines)
