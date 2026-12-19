"""Tests for ground-station access prediction: look angles and pass windows."""

from __future__ import annotations

import itertools
import math
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from apex_isr import service
from apex_isr.api import app
from fusion.access import Observer, PassWindow, look_angles, predict_passes
from fusion.sgp4 import SGP4Propagator, TLEParser

CATALOG = service.get_catalog()
BY_ID = {obj["id"]: obj for obj in CATALOG["objects"]}
CAIRO = Observer(latitude_deg=30.0444, longitude_deg=31.2357, altitude_km=0.03)


def _prop(norad_id: str) -> SGP4Propagator:
    obj = BY_ID[norad_id]
    return SGP4Propagator(TLEParser.parse(obj["line1"], obj["line2"]))


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


class TestLookAngles:
    def test_geostationary_overhead_is_near_zenith_at_geostationary_range(self):
        prop = _prop("51850")  # GOES 18, near 137 W
        _lat, lon, alt_km = prop.geodetic(0.0)
        azimuth, elevation, range_km = look_angles(
            prop, 0.0, Observer(latitude_deg=0.0, longitude_deg=lon)
        )
        assert elevation > 89.0
        assert 0.0 <= azimuth < 360.0
        assert math.isclose(range_km, alt_km, abs_tol=15.0)

    def test_far_side_of_earth_is_below_horizon(self):
        prop = _prop("51850")
        _lat, lon, _alt = prop.geodetic(0.0)
        _az, elevation, range_km = look_angles(
            prop, 0.0, Observer(latitude_deg=0.0, longitude_deg=lon + 180.0)
        )
        assert elevation < 0.0
        assert range_km > 45_000.0

    def test_angles_are_inside_valid_ranges_over_a_day(self):
        prop = _prop("25544")  # ISS
        for tsince in range(0, 1441, 37):
            azimuth, elevation, range_km = look_angles(prop, float(tsince), CAIRO)
            assert 0.0 <= azimuth < 360.0
            assert -90.0 <= elevation <= 90.0
            assert 200.0 < range_km < 15_000.0

    def test_positive_elevation_implies_short_low_earth_orbit_range(self):
        prop = _prop("25544")
        visible_ranges = []
        for minute in range(1441):
            _az, elevation, range_km = look_angles(prop, float(minute), CAIRO)
            if elevation > 0.0:
                visible_ranges.append(range_km)
        assert visible_ranges
        assert max(visible_ranges) < 4_000.0


@pytest.fixture(scope="module")
def iss_cairo() -> list[PassWindow]:
    return predict_passes(
        _prop("25544"),
        CAIRO,
        start_tsince=0.0,
        window_minutes=1440.0,
        min_elevation_deg=10.0,
        step_seconds=30.0,
    )


class TestPredictPasses:
    def test_iss_passes_over_cairo_in_a_day(self, iss_cairo):
        assert len(iss_cairo) >= 3

    def test_passes_are_sorted_and_do_not_overlap(self, iss_cairo):
        for earlier, later in itertools.pairwise(iss_cairo):
            assert earlier.aos_tsince < earlier.tca_tsince < earlier.los_tsince
            assert earlier.los_tsince <= later.aos_tsince

    def test_passes_stay_inside_the_requested_window(self, iss_cairo):
        for window in iss_cairo:
            assert window.aos_tsince >= 0.0
            assert window.los_tsince <= 1440.0

    def test_boundary_elevations_match_the_mask(self, iss_cairo):
        prop = _prop("25544")
        for window in iss_cairo:
            _az_aos, el_aos, _ = look_angles(prop, window.aos_tsince, CAIRO)
            _az_los, el_los, _ = look_angles(prop, window.los_tsince, CAIRO)
            assert abs(el_aos - 10.0) < 0.05
            assert abs(el_los - 10.0) < 0.05
            assert window.max_elevation_deg > 10.0

    def test_tca_is_the_elevation_maximum(self, iss_cairo):
        prop = _prop("25544")
        for window in iss_cairo:
            _az, el_tca, range_tca = look_angles(prop, window.tca_tsince, CAIRO)
            assert window.aos_tsince < window.tca_tsince < window.los_tsince
            assert abs(window.max_elevation_deg - el_tca) < 0.05
            assert abs(window.tca_range_km - range_tca) < 0.5
            assert el_tca >= window.max_elevation_deg - 0.05
            assert window.max_elevation_deg >= el_tca
            assert window.aos_tsince < window.tca_tsince < window.los_tsince

    def test_max_elevation_is_at_least_boundary_elevation_and_azimuths_are_valid(self, iss_cairo):
        for window in iss_cairo:
            assert 0.0 <= window.aos_azimuth_deg < 360.0
            assert 0.0 <= window.tca_azimuth_deg < 360.0
            assert 0.0 <= window.los_azimuth_deg < 360.0
            assert window.duration_seconds > 0.0
            assert math.isclose(
                window.duration_seconds,
                (window.los_tsince - window.aos_tsince) * 60.0,
                abs_tol=1e-6,
            )

    def test_higher_mask_yields_a_subset_of_lower_mask_passes(self):
        prop = _prop("25544")
        low = predict_passes(prop, CAIRO, window_minutes=1440.0, min_elevation_deg=5.0)
        high = predict_passes(prop, CAIRO, window_minutes=1440.0, min_elevation_deg=30.0)
        assert len(low) >= len(high)
        for window in high:
            assert window.max_elevation_deg >= 30.0
            assert any(
                other.aos_tsince <= window.aos_tsince and other.los_tsince >= window.los_tsince
                for other in low
            )

    def test_short_window_has_no_pass_beyond_the_window(self):
        windows = predict_passes(
            _prop("25544"), CAIRO, start_tsince=0.0, window_minutes=10.0, min_elevation_deg=10.0
        )
        for window in windows:
            assert window.aos_tsince >= 0.0
            assert window.los_tsince <= 10.0

    def test_impossible_mask_returns_no_passes(self):
        windows = predict_passes(
            _prop("25544"), CAIRO, window_minutes=120.0, min_elevation_deg=90.0
        )
        assert windows == []

    def test_invalid_inputs_are_rejected(self):
        prop = _prop("25544")
        with pytest.raises(ValueError):
            look_angles(prop, 0.0, Observer(latitude_deg=95.0, longitude_deg=0.0))
        with pytest.raises(ValueError):
            predict_passes(prop, CAIRO, window_minutes=0.0)
        with pytest.raises(ValueError):
            predict_passes(prop, CAIRO, min_elevation_deg=95.0)
        with pytest.raises(ValueError):
            predict_passes(prop, CAIRO, step_seconds=0.0)


class TestPassesServiceAndApi:
    def test_service_returns_iso_times_and_next_pass(self):
        obj = BY_ID["25544"]
        result = service.passes(
            obj["line1"],
            obj["line2"],
            {"latitude_deg": 30.0444, "longitude_deg": 31.2357, "altitude_km": 0.03},
            start_utc="2026-12-18T20:27:00Z",
            window_minutes=720.0,
            min_elevation_deg=10.0,
        )
        assert result["satellite_number"] == 25544
        assert result["window_minutes"] == 720.0
        assert result["min_elevation_deg"] == 10.0
        assert result["start_utc"].startswith("2026-12-18T20:27:00")
        assert result["count"] == len(result["passes"]) >= 1
        first = result["passes"][0]
        for key in ("aos_utc", "tca_utc", "los_utc"):
            assert first[key].endswith("Z")
            datetime.fromisoformat(first[key].replace("Z", "+00:00"))
        assert result["next_pass_utc"] == first["aos_utc"]
        assert float(first["max_elevation_deg"]) >= 10.0
        assert first["aos_utc"] < first["tca_utc"] < first["los_utc"]

    def test_service_defaults_start_to_tle_epoch(self):
        obj = BY_ID["25544"]
        result = service.passes(obj["line1"], obj["line2"], {"latitude_deg": 30.0, "longitude_deg": 31.0})
        assert result["start_utc"].startswith("2026-12-18T13:05")
        assert result["window_minutes"] == 1440.0
        assert result["min_elevation_deg"] == 10.0

    def test_service_rejects_bad_start_time(self):
        obj = BY_ID["25544"]
        with pytest.raises(ValueError):
            service.passes(obj["line1"], obj["line2"], {"latitude_deg": 30.0, "longitude_deg": 31.0}, start_utc="not-a-time")

    def test_api_passes_endpoint(self, client):
        obj = BY_ID["25544"]
        response = client.post(
            "/v1/passes",
            json={
                "line1": obj["line1"],
                "line2": obj["line2"],
                "observer": {"latitude_deg": 30.0444, "longitude_deg": 31.2357, "altitude_km": 0.03},
                "start_utc": "2026-12-18T20:27:00Z",
                "window_minutes": 360,
                "min_elevation_deg": 10,
                "step_seconds": 30,
            },
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["count"] == len(body["passes"]) >= 1
        assert "observer" in body

    @pytest.mark.parametrize(
        "overrides",
        [
            {"observer": {"latitude_deg": 95.0, "longitude_deg": 0.0}},
            {"observer": {"latitude_deg": 0.0, "longitude_deg": 190.0}},
            {"window_minutes": 0},
            {"min_elevation_deg": 95},
            {"step_seconds": 0},
            {"start_utc": "tomorrow"},
        ],
    )
    def test_api_rejects_invalid_requests(self, client, overrides):
        obj = BY_ID["25544"]
        payload = {
            "line1": obj["line1"],
            "line2": obj["line2"],
            "observer": {"latitude_deg": 30.0, "longitude_deg": 31.0},
        }
        payload.update(overrides)
        response = client.post("/v1/passes", json=payload)
        assert response.status_code == 422, (overrides, response.text)

    def test_info_lists_access_capability(self):
        info = service.get_info()
        assert "access" in info["modules"]["fusion"]
        assert any("pass" in item.lower() or "look angle" in item.lower() for item in info["capabilities"])

    def test_console_exposes_passes_view(self, client):
        page = client.get("/").text
        assert 'id="view-passes"' in page
        assert 'data-view="passes"' in page
        assert 'id="pass-form"' in page
