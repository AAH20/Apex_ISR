"""Tests for the Apex ISR service layer: API, CLI, MCP and service functions."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from apex_isr import __version__, service
from apex_isr.api import app
from apex_isr.cli import main as cli_main
from apex_isr.mcp_server import TOOL_HANDLERS, TOOLS, handle_request

ISS_LINE1 = "1 25544U 98067A   08264.51782528 -.00002182  00000-0 -11606-4 0  2927"
ISS_LINE2 = "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.72125391563537"
NOAA18_LINE1 = "1 28654U 05018A   08264.50251234  .00000089  00000-0  52760-4 0  9992"
NOAA18_LINE2 = "2 28654  99.0515 262.7745 0014091  88.2004 272.0095 14.12501587223866"
MOLNIYA_LINE1 = "1 24966U 97058A   08264.47108495  .00000018  00000-0  10000-3 0  9997"
MOLNIYA_LINE2 = "2 24966  63.1706 107.5492 7159102 264.4486  10.0618  2.00612534105082"


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


# ─── Service functions ──────────────────────────────────────────────────────


class TestServiceFunctions:
    def test_parse_tle_returns_elements(self):
        result = service.parse_tle(ISS_LINE1, ISS_LINE2)
        assert result["satellite_number"] == 25544
        assert result["inclination_deg"] == pytest.approx(51.6416)
        assert result["eccentricity"] == pytest.approx(0.0006703)
        assert result["orbital_period_minutes"] == pytest.approx(1440 / 15.72125391, rel=1e-6)
        assert result["is_deep_space"] is False

    def test_parse_tle_rejects_bad_checksum(self):
        with pytest.raises(service.SGP4Error):
            service.parse_tle(ISS_LINE1[:-1] + "0", ISS_LINE2)

    def test_propagate_iss_radius(self):
        result = service.propagate(ISS_LINE1, ISS_LINE2, [0.0, 10.0])
        assert result["satellite_number"] == 25544
        assert result["frame"] == "TEME"
        assert len(result["states"]) == 2
        for state in result["states"]:
            radius = sum(v * v for v in state["position_km"]) ** 0.5
            assert 6500.0 < radius < 7000.0

    def test_propagate_rejects_empty_times(self):
        with pytest.raises(ValueError):
            service.propagate(ISS_LINE1, ISS_LINE2, [])

    def test_conjunction_head_on(self):
        result = service.conjunction_from_states(
            {"position": [0.0, 0.0, 0.0], "velocity": [100.0, 0.0, 0.0], "object_id": "A"},
            {"position": [1000.0, 0.0, 0.0], "velocity": [-100.0, 0.0, 0.0], "object_id": "B"},
            hard_body_radius=5.0,
        )
        assert result["tca_seconds"] == pytest.approx(5.0)
        assert result["miss_distance_m"] == pytest.approx(0.0, abs=1e-6)
        assert result["collision_probability"] is None
        assert result["cdm"]["object1_id"] == "A"
        assert "CCSDS_CONJUNCTION_DATA_MESSAGE" in result["cdm_ccsds"]

    def test_conjunction_with_covariance_returns_probability(self):
        covariance = [[100.0, 0.0, 0.0], [0.0, 100.0, 0.0], [0.0, 0.0, 100.0]]
        result = service.conjunction_from_states(
            {"position": [0.0, 0.0, 0.0], "velocity": [10.0, 0.0, 0.0], "covariance": covariance},
            {"position": [0.0, 0.0, 0.0], "velocity": [10.0, 0.0, 0.0], "covariance": covariance},
            hard_body_radius=5.0,
        )
        assert result["collision_probability"] is not None
        assert 0.0 <= result["collision_probability"] <= 1.0

    def test_conjunction_rejects_bad_state(self):
        with pytest.raises(ValueError):
            service.conjunction_from_states(
                {"position": [0.0, 0.0], "velocity": [0.0, 0.0, 0.0]},
                {"position": [1.0, 0.0, 0.0], "velocity": [0.0, 0.0, 0.0]},
            )

    def test_screen_tles_finds_events(self):
        tles = [
            {"line1": ISS_LINE1, "line2": ISS_LINE2},
            {"line1": NOAA18_LINE1, "line2": NOAA18_LINE2},
            {"line1": MOLNIYA_LINE1, "line2": MOLNIYA_LINE2},
        ]
        result = service.screen_tles(tles, window_minutes=60.0, step_minutes=10.0, threshold_km=100_000.0)
        assert result["objects_screened"] == 3
        assert result["pairs_screened"] == 3
        assert result["samples_per_object"] == 7
        events = result["conjunction_events"]
        assert len(events) == 3
        distances = [event["miss_distance_km"] for event in events]
        assert distances == sorted(distances)
        for event in events:
            assert event["miss_distance_km"] <= 100_000.0
            assert len(event["r1_at_tca_km"]) == 3

    def test_screen_tles_threshold_filters(self):
        tles = [
            {"line1": ISS_LINE1, "line2": ISS_LINE2},
            {"line1": NOAA18_LINE1, "line2": NOAA18_LINE2},
        ]
        result = service.screen_tles(tles, window_minutes=60.0, step_minutes=10.0, threshold_km=1e-6)
        assert result["conjunction_events"] == []

    def test_screen_tles_rejects_single_tle(self):
        with pytest.raises(ValueError):
            service.screen_tles([{"line1": ISS_LINE1, "line2": ISS_LINE2}])

    def test_assess_threat_returns_score_and_alert(self):
        track = {
            "track_id": "TRK-1",
            "position": (10.0, 10.0),
            "velocity": (0.0, 0.0),
            "altitude": 100.0,
            "status": "confirmed",
            "hits": 6,
            "history": [],
        }
        result = service.assess_threat(track, {"asset_position": (0.0, 0.0), "asset_radius": 50.0})
        assert result["track_id"] == "TRK-1"
        assert result["level"] in {"NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL"}
        assert 0.0 <= result["score"] <= 1.0
        assert 0.0 <= result["confidence"] <= 1.0
        assert result["intent"]
        assert result["behavior_pattern"]
        assert result["alert"]["message"]
        assert result["alert"]["recommended_action"]

    def test_resolve_entities_merges_across_sources(self):
        observations = [
            {"source": "osint", "entity_type": "person", "name": "Alice Smith", "aliases": ["A. Smith"]},
            {"source": "sigint", "entity_type": "person", "name": "Alice Smith"},
            {"source": "osint", "entity_type": "person", "name": "Bob Jones"},
        ]
        result = service.resolve_entities(observations)
        assert result["entity_count"] == 2
        alice = result["entities"][0]
        assert "Alice Smith" in alice["names"]
        assert alice["observation_count"] == 2
        assert alice["sources"] == ["osint", "sigint"]
        assert alice["confidence"] > 0.0
        bob = result["entities"][1]
        assert bob["names"] == ["Bob Jones"]

    def test_resolve_entities_rejects_unknown_source(self):
        with pytest.raises(ValueError):
            service.resolve_entities(
                [{"source": "magic", "entity_type": "person", "name": "Alice"}]
            )

    def test_get_info_lists_capabilities_and_limits(self):
        info = service.get_info()
        assert info["version"] == __version__
        assert info["license"] == "AGPL-3.0"
        assert any("SGP4" in item for item in info["capabilities"])
        assert any("Cursor-on-Target" in item for item in info["capabilities"])
        assert "cot" in info["modules"]["isr"]
        assert any("STANAG" in item for item in info["not_implemented"])


# ─── HTTP API ───────────────────────────────────────────────────────────────


class TestAPI:
    def test_health(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"
        assert response.json()["version"] == __version__

    def test_info(self, client):
        response = client.get("/v1/info")
        assert response.status_code == 200
        assert response.json()["project"] == "Apex ISR"

    def test_openapi_lists_endpoints(self, client):
        response = client.get("/openapi.json")
        assert response.status_code == 200
        paths = response.json()["paths"]
        for path in ("/health", "/v1/tle/parse", "/v1/propagate", "/v1/conjunction", "/v1/screen"):
            assert path in paths

    def test_tle_parse(self, client):
        response = client.post("/v1/tle/parse", json={"line1": ISS_LINE1, "line2": ISS_LINE2})
        assert response.status_code == 200
        assert response.json()["satellite_number"] == 25544

    def test_tle_parse_invalid_returns_422(self, client):
        response = client.post("/v1/tle/parse", json={"line1": "1 nope", "line2": "2 nope"})
        assert response.status_code == 422

    def test_propagate(self, client):
        response = client.post(
            "/v1/propagate",
            json={"line1": ISS_LINE1, "line2": ISS_LINE2, "tsince_minutes": [0.0, 5.0]},
        )
        assert response.status_code == 200
        assert len(response.json()["states"]) == 2

    def test_conjunction(self, client):
        response = client.post(
            "/v1/conjunction",
            json={
                "object1": {"position": [0, 0, 0], "velocity": [100, 0, 0]},
                "object2": {"position": [1000, 0, 0], "velocity": [-100, 0, 0]},
                "hard_body_radius": 5.0,
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["tca_seconds"] == pytest.approx(5.0)
        assert "cdm_ccsds" in body

    def test_screen(self, client):
        response = client.post(
            "/v1/screen",
            json={
                "tles": [
                    {"line1": ISS_LINE1, "line2": ISS_LINE2},
                    {"line1": NOAA18_LINE1, "line2": NOAA18_LINE2},
                ],
                "window_minutes": 60.0,
                "step_minutes": 10.0,
                "threshold_km": 100_000.0,
            },
        )
        assert response.status_code == 200
        assert response.json()["objects_screened"] == 2

    def test_screen_requires_two_tles(self, client):
        response = client.post(
            "/v1/screen",
            json={"tles": [{"line1": ISS_LINE1, "line2": ISS_LINE2}]},
        )
        assert response.status_code == 422

    def test_threat_assess(self, client):
        response = client.post(
            "/v1/threat/assess",
            json={
                "track": {
                    "track_id": "TRK-9",
                    "position": [10.0, 10.0],
                    "velocity": [0.0, 0.0],
                    "altitude": 100.0,
                    "status": "confirmed",
                    "hits": 6,
                },
                "context": {"asset_position": [0.0, 0.0], "asset_radius": 50.0},
            },
        )
        assert response.status_code == 200
        assert response.json()["track_id"] == "TRK-9"

    def test_entities_resolve(self, client):
        response = client.post(
            "/v1/entities/resolve",
            json={
                "observations": [
                    {"source": "osint", "entity_type": "person", "name": "Alice Smith"},
                    {"source": "sigint", "entity_type": "person", "name": "Alice Smith"},
                ]
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["entity_count"] == 1
        assert body["entities"][0]["observation_count"] == 2

    def test_entities_resolve_invalid_source_is_422(self, client):
        response = client.post(
            "/v1/entities/resolve",
            json={"observations": [{"source": "magic", "entity_type": "person", "name": "Alice"}]},
        )
        assert response.status_code == 422


# ─── MCP server ─────────────────────────────────────────────────────────────


class TestMCPServer:
    def test_initialize(self):
        response = handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}
        )
        assert response["result"]["serverInfo"]["name"] == "apex-isr"
        assert response["result"]["capabilities"] == {"tools": {}}

    def test_initialized_notification_has_no_response(self):
        assert handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    def test_tools_list(self):
        response = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {tool["name"] for tool in response["result"]["tools"]}
        assert names == set(TOOL_HANDLERS)
        assert "isr_parse_tle" in names
        assert len(response["result"]["tools"]) == len(TOOLS)

    def test_tools_call_parse(self):
        response = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "isr_parse_tle",
                    "arguments": {"line1": ISS_LINE1, "line2": ISS_LINE2},
                },
            }
        )
        result = response["result"]
        assert result["isError"] is False
        payload = json.loads(result["content"][0]["text"])
        assert payload["satellite_number"] == 25544

    def test_tools_call_bad_tle_is_error_content(self):
        response = handle_request(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "isr_parse_tle", "arguments": {"line1": "bad", "line2": "bad"}},
            }
        )
        assert response["result"]["isError"] is True

    def test_unknown_tool_returns_error(self):
        response = handle_request(
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "nope", "arguments": {}}}
        )
        assert response["error"]["code"] == -32602

    def test_unknown_method_returns_error(self):
        response = handle_request({"jsonrpc": "2.0", "id": 6, "method": "does/not/exist"})
        assert response["error"]["code"] == -32601

    def test_ping(self):
        response = handle_request({"jsonrpc": "2.0", "id": 7, "method": "ping"})
        assert response["result"] == {}


# ─── CLI ────────────────────────────────────────────────────────────────────


class TestCLI:
    def test_info(self, capsys):
        assert cli_main(["info"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["project"] == "Apex ISR"

    def test_parse_from_file(self, tmp_path, capsys):
        tle_file = tmp_path / "iss.tle"
        tle_file.write_text(f"ISS (ZARYA)\n{ISS_LINE1}\n{ISS_LINE2}\n", encoding="utf-8")
        assert cli_main(["parse", str(tle_file)]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["satellite_number"] == 25544

    def test_propagate_minutes(self, tmp_path, capsys):
        tle_file = tmp_path / "iss.tle"
        tle_file.write_text(f"{ISS_LINE1}\n{ISS_LINE2}\n", encoding="utf-8")
        assert cli_main(["propagate", str(tle_file), "--minutes", "0,10"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert len(payload["states"]) == 2

    def test_screen_catalog(self, tmp_path, capsys):
        tle_file = tmp_path / "catalog.tle"
        tle_file.write_text(
            f"{ISS_LINE1}\n{ISS_LINE2}\n{NOAA18_LINE1}\n{NOAA18_LINE2}\n", encoding="utf-8"
        )
        assert (
            cli_main(
                [
                    "screen",
                    str(tle_file),
                    "--window-minutes",
                    "60",
                    "--step-minutes",
                    "10",
                    "--threshold-km",
                    "100000",
                ]
            )
            == 0
        )
        payload = json.loads(capsys.readouterr().out)
        assert payload["objects_screened"] == 2

    def test_invalid_tle_returns_code_2(self, tmp_path, capsys):
        tle_file = tmp_path / "bad.tle"
        tle_file.write_text("1 bad\n2 bad\n", encoding="utf-8")
        assert cli_main(["parse", str(tle_file)]) == 2
        assert "error:" in capsys.readouterr().err
