"""Vallado SGP4 verification-vector tests.

The reference states are from Vallado et al., AIAA 2006-6753 ("Revisiting
Spacetrack Report #3"), ``tcppver.out`` (WGS72, TEME, km and km/s), as
distributed with the MIT-licensed python-sgp4 project.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fusion.sgp4 import SGP4Propagator, TLEParser

DATA = Path(__file__).parent / "data" / "vallado_vectors.json"
VECTORS = json.loads(DATA.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "case",
    VECTORS["cases"],
    ids=lambda case: f"sat-{case['satellite_number']}",
)
def test_vallado_reference_vectors(case):
    tle = TLEParser.parse(case["line1"], case["line2"])
    prop = SGP4Propagator(tle)
    assert prop.is_deep_space() is case["deep_space"]
    for state in case["states"]:
        position, velocity = prop.propagate(state["tsince_minutes"])
        position_error = max(abs(a - b) for a, b in zip(position, state["position_km"]))
        velocity_error = max(abs(a - b) for a, b in zip(velocity, state["velocity_km_s"]))
        assert position_error < VECTORS["tolerance_km"], state
        assert velocity_error < VECTORS["tolerance_km_s"], state


def test_vector_set_covers_near_earth_and_deep_space():
    cases = VECTORS["cases"]
    deep_space = sum(1 for case in cases if case["deep_space"])
    assert len(cases) >= 10
    assert 0 < deep_space < len(cases)
    assert sum(len(case["states"]) for case in cases) >= 30
