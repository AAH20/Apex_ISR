"""Tests for the bundled catalog, geodetic propagation and epoch-aligned screening."""

from __future__ import annotations

import math

import pytest
from fastapi.testclient import TestClient

from apex_isr import service
from apex_isr.api import app
from fusion.sgp4 import TLEParser

ISS_LINE1 = "1 25544U 98067A   08264.51782528 -.00002182  00000-0 -11606-4 0  2927"
ISS_LINE2 = "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.72125391563537"
NOAA18_LINE1 = "1 28654U 05018A   08264.50251234  .00000089  00000-0  52760-4 0  9992"
NOAA18_LINE2 = "2 28654  99.0515 262.7745 0014091  88.2004 272.0095 14.12501587223866"


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def _with_epoch_day(line1: str, epoch_day: float) -> str:
    """Return line 1 with a replaced epoch-day field and a recomputed checksum."""
    body = line1[:20] + f"{epoch_day:12.8f}" + line1[32:68]
    checksum = sum(int(ch) if ch.isdigit() else (1 if ch == "-" else 0) for ch in body)
    return body + str(checksum % 10)


class TestGeodeticPropagation:
    def test_geodetic_fields_present_when_requested(self):
        state = service.propagate(ISS_LINE1, ISS_LINE2, [0.0], geodetic=True)["states"][0]
        assert -90.0 <= state["latitude_deg"] <= 90.0
        assert -180.0 <= state["longitude_deg"] <= 180.0
        assert 300.0 < state["altitude_km"] < 500.0

    def test_altitude_consistent_with_radius(self):
        state = service.propagate(ISS_LINE1, ISS_LINE2, [0.0], geodetic=True)["states"][0]
        radius_km = math.sqrt(sum(component * component for component in state["position_km"]))
        assert abs((radius_km - 6371.0) - state["altitude_km"]) < 25.0

    def test_geodetic_is_off_by_default(self):
        state = service.propagate(ISS_LINE1, ISS_LINE2, [0.0])["states"][0]
        assert "latitude_deg" not in state
        assert "altitude_km" not in state

    def test_geodetic_moves_with_time(self):
        states = service.propagate(ISS_LINE1, ISS_LINE2, [0.0, 45.0], geodetic=True)["states"]
        assert states[0]["longitude_deg"] != pytest.approx(states[1]["longitude_deg"], abs=0.5)

    def test_api_propagate_accepts_geodetic(self, client):
        response = client.post(
            "/v1/propagate",
            json={"line1": ISS_LINE1, "line2": ISS_LINE2, "tsince_minutes": [0.0, 10.0], "geodetic": True},
        )
        assert response.status_code == 200
        states = response.json()["states"]
        assert len(states) == 2
        assert all("altitude_km" in state for state in states)


class TestCatalog:
    def test_catalog_objects_are_valid_tles(self):
        catalog = service.get_catalog()
        objects = catalog["objects"]
        assert catalog["count"] == len(objects) >= 12
        assert "CelesTrak" in catalog["source"]
        assert {"LEO", "MEO", "GEO"} <= {obj["regime"] for obj in objects}
        for obj in objects:
            assert len(obj["line1"]) == 69
            assert len(obj["line2"]) == 69
            parsed = TLEParser.parse(obj["line1"], obj["line2"])
            assert str(parsed.satellite_number) == obj["id"]
            assert obj["name"]
            assert obj["epoch_utc"].endswith("Z")

    def test_catalog_ids_and_names_unique(self):
        objects = service.get_catalog()["objects"]
        assert len({obj["id"] for obj in objects}) == len(objects)
        assert len({obj["name"] for obj in objects}) == len(objects)

    def test_catalog_endpoint(self, client):
        response = client.get("/v1/catalog")
        assert response.status_code == 200
        body = response.json()
        assert body["count"] == len(body["objects"])
        assert body["objects"][0]["line1"].startswith("1 ")


class TestEpochAlignedScreening:
    def test_same_orbit_with_shifted_epoch_is_not_a_conjunction(self):
        shifted = _with_epoch_day(ISS_LINE1, 264.51782528 + 10.0 / 1440.0)
        tles = [
            {"line1": ISS_LINE1, "line2": ISS_LINE2},
            {"line1": shifted, "line2": ISS_LINE2},
        ]
        result = service.screen_tles(tles, window_minutes=60.0, step_minutes=10.0, threshold_km=10.0)
        assert result["conjunction_events"] == []
        assert result["reference_epoch_day"] == pytest.approx(264.51782528 + 10.0 / 1440.0, abs=1e-7)

    def test_identical_epoch_same_orbit_coincides(self):
        result = service.screen_tles(
            [{"line1": ISS_LINE1, "line2": ISS_LINE2}, {"line1": ISS_LINE1, "line2": ISS_LINE2}],
            window_minutes=60.0,
            step_minutes=10.0,
            threshold_km=10.0,
        )
        events = result["conjunction_events"]
        assert len(events) == 1
        assert events[0]["miss_distance_km"] == pytest.approx(0.0, abs=1e-6)

    def test_reference_epoch_utc(self):
        result = service.screen_tles(
            [{"line1": NOAA18_LINE1, "line2": NOAA18_LINE2}, {"line1": ISS_LINE1, "line2": ISS_LINE2}],
            window_minutes=30.0,
            step_minutes=10.0,
            threshold_km=100_000.0,
        )
        assert result["reference_epoch_day"] == pytest.approx(264.51782528, abs=1e-7)
        assert result["reference_epoch_utc"].startswith("2008-09-20")
        assert result["reference_epoch_utc"].endswith("Z")
