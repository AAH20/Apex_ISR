"""Tests for Cursor-on-Target (CoT) XML encoding and CDM KVN rendering."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from apex_isr import service
from apex_isr.api import app
from apex_isr.mcp_server import TOOL_HANDLERS, handle_request
from fusion.conjunction import CDM, cdm_to_kvn
from isr.cot import COT_VERSION, track_to_cot

FIXED_TIME = datetime(2026, 1, 1, 12, 0, 0, 250000, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


# ─── CoT ────────────────────────────────────────────────────────────────────


class TestTrackToCoT:
    def test_returns_well_formed_xml(self):
        xml = track_to_cot("TRK-1", 30.0, 31.2, 120.5, time=FIXED_TIME)
        root = ET.fromstring(xml)
        assert root.tag == "event"
        assert root.attrib["version"] == COT_VERSION
        assert root.attrib["uid"] == "TRK-1"
        assert root.attrib["type"] == "a-u-G"

    def test_timestamps_are_utc_with_milliseconds(self):
        xml = track_to_cot("TRK-1", 30.0, 31.2, time=FIXED_TIME, stale_seconds=90)
        root = ET.fromstring(xml)
        assert root.attrib["time"] == "2026-01-01T12:00:00.250Z"
        assert root.attrib["start"] == "2026-01-01T12:00:00.250Z"
        assert root.attrib["stale"] == "2026-01-01T12:01:30.250Z"

    def test_accepts_iso_string_time(self):
        xml = track_to_cot("TRK-1", 30.0, 31.2, time="2026-01-01T12:00:00Z")
        root = ET.fromstring(xml)
        assert root.attrib["time"] == "2026-01-01T12:00:00.000Z"

    def test_point_attributes(self):
        xml = track_to_cot("TRK-1", 30.123456, -31.5, 250.0, time=FIXED_TIME)
        point = ET.fromstring(xml).find("point")
        assert point is not None
        assert point.attrib["lat"] == "30.123456"
        assert point.attrib["lon"] == "-31.500000"
        assert point.attrib["hae"] == "250.0"

    def test_detail_contains_contact_track_and_remarks(self):
        xml = track_to_cot(
            "TRK-1",
            30.0,
            31.2,
            time=FIXED_TIME,
            callsign="EAGLE-1",
            speed=120.0,
            course=45.0,
            remarks="<untrusted> & \"quoted\"",
        )
        root = ET.fromstring(xml)
        detail = root.find("detail")
        assert detail is not None
        assert detail.find("contact").attrib["callsign"] == "EAGLE-1"
        track = detail.find("track")
        assert track.attrib["speed"] == "120.000"
        assert track.attrib["course"] == "45.000"
        assert detail.find("remarks").text == "<untrusted> & \"quoted\""

    def test_detail_omitted_when_no_optional_fields(self):
        xml = track_to_cot("TRK-1", 0.0, 0.0, time=FIXED_TIME)
        assert "<detail>" not in xml

    def test_escapes_uid_and_callsign(self):
        xml = track_to_cot("A & B", 0.0, 0.0, time=FIXED_TIME, callsign='X"Y')
        root = ET.fromstring(xml)
        assert root.attrib["uid"] == "A & B"
        assert root.find("detail").find("contact").attrib["callsign"] == 'X"Y'

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"lat": 91.0, "lon": 0.0},
            {"lat": -91.0, "lon": 0.0},
            {"lat": 0.0, "lon": 181.0},
            {"lat": 0.0, "lon": -181.0},
            {"lat": 0.0, "lon": 0.0, "stale_seconds": -1.0},
            {"lat": float("nan"), "lon": 0.0},
            {"lat": 0.0, "lon": 0.0, "ce": -1.0},
        ],
    )
    def test_invalid_arguments_raise_value_error(self, kwargs):
        with pytest.raises(ValueError):
            track_to_cot("TRK-1", **kwargs)

    def test_blank_uid_rejected(self):
        with pytest.raises(ValueError):
            track_to_cot("  ", 0.0, 0.0)


class TestCoTServiceSurfaces:
    def test_service_format_cot(self):
        result = service.format_cot(
            "TRK-1", 30.0, 31.2, 10.0, time="2026-01-01T12:00:00Z", callsign="EAGLE"
        )
        assert result["uid"] == "TRK-1"
        assert result["cot_type"] == "a-u-G"
        assert "<event" in result["cot_xml"]
        assert "EAGLE" in result["cot_xml"]

    def test_api_format_cot(self, client):
        response = client.post(
            "/v1/format/cot",
            json={
                "uid": "TRK-7",
                "lat": 30.0,
                "lon": 31.2,
                "hae": 5.0,
                "time": "2026-01-01T12:00:00Z",
                "callsign": "EAGLE",
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["uid"] == "TRK-7"
        root = ET.fromstring(body["cot_xml"])
        assert root.attrib["uid"] == "TRK-7"

    def test_api_format_cot_rejects_bad_latitude(self, client):
        response = client.post("/v1/format/cot", json={"uid": "T", "lat": 95.0, "lon": 0.0})
        assert response.status_code == 422

    def test_mcp_tool_to_cot(self):
        assert "isr_to_cot" in TOOL_HANDLERS
        response = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "isr_to_cot",
                    "arguments": {"uid": "TRK-1", "lat": 30.0, "lon": 31.2},
                },
            }
        )
        assert response["result"]["isError"] is False
        assert "event" in response["result"]["content"][0]["text"]

    def test_cli_cot(self, capsys):
        from apex_isr.cli import main as cli_main

        assert cli_main(["cot", "--uid", "TRK-1", "--lat", "30", "--lon", "31"]) == 0
        out = capsys.readouterr().out
        assert "<event" in out
        assert ET.fromstring(out).attrib["uid"] == "TRK-1"


# ─── CDM KVN ────────────────────────────────────────────────────────────────


def _sample_cdm() -> CDM:
    return CDM(
        object1_id="25544",
        object2_id="28654",
        tca=5.0,
        miss_distance=250.0,
        r1_at_tca=[500.0, 0.0, 0.0],
        r2_at_tca=[750.0, 0.0, 0.0],
        collision_probability=None,
        hard_body_radius=5.0,
        epoch=0.0,
    )


class TestCDMKVN:
    def test_header_fields(self):
        kvn = cdm_to_kvn(
            _sample_cdm(),
            creation_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
            epoch=datetime(2026, 1, 1, tzinfo=timezone.utc),
            relative_speed=200.0,
            object1_velocity=[10.0, 0.0, 0.0],
            object2_velocity=[-10.0, 0.0, 0.0],
        )
        lines = kvn.splitlines()
        assert "CCSDS_CDM_VERS = 1.0" in lines
        assert "ORIGINATOR = APEX-ISR" in lines
        assert any(line.startswith("CREATION_DATE = 2026-01-01T00:00:00.000") for line in lines)
        assert "TCA = 2026-01-01T00:00:05.000" in lines
        assert "MISS_DISTANCE = 250.000000 [m]" in lines
        assert "RELATIVE_SPEED = 200.000000 [m/s]" in lines
        assert any(line.startswith("MESSAGE_ID = APEX-ISR-") for line in lines)

    def test_object_segments(self):
        kvn = cdm_to_kvn(
            _sample_cdm(),
            creation_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
            epoch=datetime(2026, 1, 1, tzinfo=timezone.utc),
            object1_velocity=[10.0, 0.0, 0.0],
            object2_velocity=[-10.0, 0.0, 0.0],
        )
        lines = kvn.splitlines()
        assert lines.count("---") == 2
        assert "OBJECT = OBJECT1" in lines
        assert "OBJECT = OBJECT2" in lines
        assert "OBJECT_DESIGNATOR = 25544" in lines
        assert "OBJECT_DESIGNATOR = 28654" in lines
        assert "POSITION_X = 500.000000 [m]" in lines
        assert "POSITION_X = 750.000000 [m]" in lines
        assert "VELOCITY_X = 10.000000 [m/s]" in lines
        assert "VELOCITY_X = -10.000000 [m/s]" in lines

    def test_without_epoch_tca_is_seconds_with_comment(self):
        kvn = cdm_to_kvn(
            _sample_cdm(),
            creation_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        assert "TCA = 5.000000" in kvn
        assert "TCA is expressed as seconds from epoch" in kvn

    def test_without_velocities_omits_velocity_lines(self):
        kvn = cdm_to_kvn(_sample_cdm(), creation_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        assert "VELOCITY_X" not in kvn

    def test_service_conjunction_includes_kvn(self):
        result = service.conjunction_from_states(
            {"position": [0.0, 0.0, 0.0], "velocity": [100.0, 0.0, 0.0], "object_id": "A"},
            {"position": [1000.0, 0.0, 0.0], "velocity": [-100.0, 0.0, 0.0], "object_id": "B"},
            hard_body_radius=5.0,
        )
        kvn = result["cdm_kvn"]
        assert "CCSDS_CDM_VERS = 1.0" in kvn
        assert "TCA = 5.000000" in kvn
        assert "MISS_DISTANCE = 0.000000 [m]" in kvn
