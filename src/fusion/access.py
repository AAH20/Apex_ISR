"""Ground-station access prediction: look angles and visibility windows.

Geometry is computed from SGP4 TEME positions and a WGS-72 geodetic observer,
using the same GMST convention as :class:`fusion.sgp4.CoordinateTransform`.
Elevation is measured above the local geodetic horizon, azimuth clockwise from
true north, and range is slant range in kilometres.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np

from .sgp4 import CoordinateTransform, SGP4Propagator, _gstime

__all__ = ["Observer", "PassWindow", "look_angles", "predict_passes"]

_GOLDEN = (math.sqrt(5.0) - 1.0) / 2.0
_GOLDEN_TOLERANCE_MINUTES = 1.0e-5


@dataclass(frozen=True)
class Observer:
    """A ground station in WGS-72 geodetic coordinates."""

    latitude_deg: float
    longitude_deg: float
    altitude_km: float = 0.0

    def __post_init__(self) -> None:
        if not all(math.isfinite(v) for v in (self.latitude_deg, self.longitude_deg, self.altitude_km)):
            raise ValueError("observer coordinates must be finite numbers")
        if not -90.0 <= self.latitude_deg <= 90.0:
            raise ValueError("observer latitude_deg must be within [-90, 90]")
        if not -180.0 <= self.longitude_deg <= 180.0:
            raise ValueError("observer longitude_deg must be within [-180, 180]")
        if not -0.5 <= self.altitude_km <= 10.0:
            raise ValueError("observer altitude_km must be within [-0.5, 10] km")


@dataclass(frozen=True)
class PassWindow:
    """One complete visibility window above a minimum elevation mask."""

    aos_tsince: float
    tca_tsince: float
    los_tsince: float
    max_elevation_deg: float
    aos_azimuth_deg: float
    tca_azimuth_deg: float
    los_azimuth_deg: float
    tca_range_km: float
    duration_seconds: float

    def to_dict(self) -> dict[str, float]:
        """Return the window as a plain dictionary."""
        return asdict(self)


def _local_basis(observer: Observer) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return the local geodetic up/east/north unit vectors in ECEF."""
    lat = math.radians(observer.latitude_deg)
    lon = math.radians(observer.longitude_deg)
    cos_lat, sin_lat = math.cos(lat), math.sin(lat)
    cos_lon, sin_lon = math.cos(lon), math.sin(lon)
    up = np.array([cos_lat * cos_lon, cos_lat * sin_lon, sin_lat])
    east = np.array([-sin_lon, cos_lon, 0.0])
    north = np.array([-sin_lat * cos_lon, -sin_lat * sin_lon, cos_lat])
    return up, east, north


def _ecef_to_teme(vector: np.ndarray, gmst: float) -> np.ndarray:
    cos_g, sin_g = math.cos(gmst), math.sin(gmst)
    return np.array(
        [
            vector[0] * cos_g - vector[1] * sin_g,
            vector[0] * sin_g + vector[1] * cos_g,
            vector[2],
        ]
    )


def look_angles(
    propagator: SGP4Propagator, tsince: float, observer: Observer
) -> tuple[float, float, float]:
    """Compute look angles from ``observer`` to the satellite at ``tsince``.

    Args:
        propagator: Initialised SGP4/SDP4 propagator.
        tsince: Time since the TLE epoch in minutes.
        observer: Ground station (WGS-72 geodetic).

    Returns:
        Tuple of ``(azimuth_deg, elevation_deg, range_km)``.
    """
    if not isinstance(observer, Observer):
        raise ValueError("observer must be an Observer instance")
    if not math.isfinite(float(tsince)):
        raise ValueError("tsince must be a finite number")

    epoch_jd = propagator.epoch_julian_date
    satellite_teme = propagator.propagate(float(tsince))[0]
    observer_teme = CoordinateTransform.geodetic_to_teme(
        observer.latitude_deg, observer.longitude_deg, observer.altitude_km, float(tsince), epoch_jd
    )
    rho = satellite_teme - observer_teme
    range_km = float(np.linalg.norm(rho))
    if range_km <= 0.0:
        raise ValueError("satellite coincides with the observer")
    unit = rho / range_km

    gmst = _gstime(epoch_jd + float(tsince) / 1440.0)
    up, east, north = _local_basis(observer)
    up_teme = _ecef_to_teme(up, gmst)
    east_teme = _ecef_to_teme(east, gmst)
    north_teme = _ecef_to_teme(north, gmst)

    elevation = math.degrees(math.asin(max(-1.0, min(1.0, float(np.dot(unit, up_teme))))))
    azimuth = math.degrees(math.atan2(float(np.dot(unit, east_teme)), float(np.dot(unit, north_teme)))) % 360.0
    return azimuth, elevation, range_km


def _elevation(propagator: SGP4Propagator, tsince: float, observer: Observer) -> float:
    return look_angles(propagator, tsince, observer)[1]


def _bisect_crossing(
    propagator: SGP4Propagator,
    observer: Observer,
    time_below: float,
    time_above: float,
    min_elevation_deg: float,
) -> float:
    """Bisect an elevation-mask crossing between a below and an above sample."""
    low, high = time_below, time_above
    for _ in range(48):
        mid = 0.5 * (low + high)
        if _elevation(propagator, mid, observer) >= min_elevation_deg:
            high = mid
        else:
            low = mid
        if abs(high - low) < 1.0e-6:
            break
    return 0.5 * (low + high)


def _refine_peak(
    propagator: SGP4Propagator, observer: Observer, low: float, high: float
) -> float:
    """Golden-section search for the time of maximum elevation in [low, high]."""
    if high - low < 1.0e-9:
        return 0.5 * (low + high)
    left, right = low, high
    c = right - _GOLDEN * (right - left)
    d = left + _GOLDEN * (right - left)
    f_c = _elevation(propagator, c, observer)
    f_d = _elevation(propagator, d, observer)
    for _ in range(60):
        if f_c > f_d:
            right, d, f_d = d, c, f_c
            c = right - _GOLDEN * (right - left)
            f_c = _elevation(propagator, c, observer)
        else:
            left, c, f_c = c, d, f_d
            d = left + _GOLDEN * (right - left)
            f_d = _elevation(propagator, d, observer)
        if right - left < _GOLDEN_TOLERANCE_MINUTES:
            break
    return 0.5 * (left + right)


def predict_passes(
    propagator: SGP4Propagator,
    observer: Observer,
    start_tsince: float = 0.0,
    window_minutes: float = 1440.0,
    min_elevation_deg: float = 10.0,
    step_seconds: float = 30.0,
) -> list[PassWindow]:
    """Predict complete passes of one object above an elevation mask.

    A pass is reported only when both its rise (AOS) and set (LOS) occur inside
    the requested window; objects that remain above the mask for the whole
    window produce no pass entries.

    Args:
        propagator: Initialised SGP4/SDP4 propagator.
        observer: Ground station.
        start_tsince: Window start, minutes since the TLE epoch.
        window_minutes: Window length in minutes (positive).
        min_elevation_deg: Elevation mask in degrees, [0, 90].
        step_seconds: Sampling step in seconds (positive).

    Returns:
        Pass windows sorted by acquisition of signal.
    """
    if not all(
        math.isfinite(float(v)) for v in (start_tsince, window_minutes, min_elevation_deg, step_seconds)
    ):
        raise ValueError("pass prediction parameters must be finite numbers")
    if window_minutes <= 0.0:
        raise ValueError("window_minutes must be positive")
    if not 0.0 <= min_elevation_deg <= 90.0:
        raise ValueError("min_elevation_deg must be within [0, 90]")
    if step_seconds <= 0.0:
        raise ValueError("step_seconds must be positive")

    start = float(start_tsince)
    end = start + float(window_minutes)
    step_minutes = float(step_seconds) / 60.0
    samples: list[float] = []
    current = start
    while current < end:
        samples.append(current)
        current += step_minutes
    samples.append(end)

    times: list[float] = []
    above: list[bool] = []
    for sample in samples:
        times.append(sample)
        above.append(_elevation(propagator, sample, observer) >= min_elevation_deg)

    passes: list[PassWindow] = []
    index = 0
    last = len(times) - 1
    while index <= last:
        if not above[index]:
            index += 1
            continue
        run_start = index
        while index + 1 <= last and above[index + 1]:
            index += 1
        run_end = index
        index += 1

        # Only complete passes: rise and set must both happen inside the window.
        if run_start == 0 or run_end == last:
            continue

        aos = _bisect_crossing(
            propagator, observer, times[run_start - 1], times[run_start], min_elevation_deg
        )
        los = _bisect_crossing(
            propagator, observer, times[run_end + 1], times[run_end], min_elevation_deg
        )

        peak_index = max(range(run_start, run_end + 1), key=lambda i: _elevation(propagator, times[i], observer))
        low = max(aos, times[max(run_start, peak_index - 1)])
        high = min(los, times[min(run_end, peak_index + 1)])
        if high - low < step_minutes * 2.0 and run_start < peak_index < run_end:
            low, high = times[peak_index - 1], times[peak_index + 1]
        tca = _refine_peak(propagator, observer, low, high)
        tca_azimuth, tca_elevation, tca_range = look_angles(propagator, tca, observer)
        aos_azimuth, _aos_elevation, _aos_range = look_angles(propagator, aos, observer)
        los_azimuth, _los_elevation, _los_range = look_angles(propagator, los, observer)

        passes.append(
            PassWindow(
                aos_tsince=aos,
                tca_tsince=tca,
                los_tsince=los,
                max_elevation_deg=tca_elevation,
                aos_azimuth_deg=aos_azimuth,
                tca_azimuth_deg=tca_azimuth,
                los_azimuth_deg=los_azimuth,
                tca_range_km=tca_range,
                duration_seconds=(los - aos) * 60.0,
            )
        )
    return passes
