"""Signal-level evidence pack tying buyer claims to shipped artifacts."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from apex_isr.api import app
from apex_isr.growth import BUYER_SIGNALS, build_buyer_brief, build_evidence_pack

client = TestClient(app)


class TestEvidencePack:
    def test_empty_signals_return_every_registry_item(self):
        pack = build_evidence_pack([], version="0.18.0")
        assert pack["selected_signals"] == []
        assert pack["version"] == "0.18.0"
        assert pack["item_count"] == 9
        assert [item["order"] for item in pack["items"]] == list(range(1, 10))
        covered = {item["signal_id"] for item in pack["items"]}
        assert covered == {signal.id for signal in BUYER_SIGNALS}
        for item in pack["items"]:
            assert item["claim"] and item["artifact"] and item["verify"] and item["boundary"]
            assert item["signal_label"]
            assert isinstance(item["commands"], list)

    def test_filter_keeps_signal_registry_order(self):
        pack = build_evidence_pack(["research", "offline"], version="0.18.0")
        assert pack["selected_signals"] == ["research", "offline"]
        assert [item["id"] for item in pack["items"]] == [
            "offline-console",
            "offline-snapshot",
            "research-sgp4",
            "research-evaluation",
        ]
        assert pack["item_count"] == 4

    def test_signals_are_deduplicated(self):
        pack = build_evidence_pack(["standards", "standards"], version="0.18.0")
        assert pack["selected_signals"] == ["standards"]
        assert [item["id"] for item in pack["items"]] == ["standards-cot", "standards-cdm"]

    def test_unknown_signal_rejected(self):
        with pytest.raises(ValueError):
            build_evidence_pack(["not-a-signal"], version="0.18.0")

    def test_commands_reference_shipped_surfaces(self):
        pack = build_evidence_pack([], version="0.18.0")
        commands = [command for item in pack["items"] for command in item["commands"]]
        assert any("apex-isr cot" in command for command in commands)
        assert any("openapi.json" in command for command in commands)
        assert any("/v1/live/hazards" in command for command in commands)
        assert any("/v1/live/aviation?lat=51.4700" in command for command in commands)
        assert any("tests/test_vallado.py" in command for command in commands)
        assert any("evaluation/run_evaluation.py" in command for command in commands)


class TestEvidenceApi:
    def test_evidence_endpoint_filters_selected_signals(self):
        response = client.post("/v1/buyers/evidence", json={"signals": ["standards"]})
        assert response.status_code == 200
        body = response.json()
        assert body["selected_signals"] == ["standards"]
        assert body["item_count"] == 2
        assert [item["id"] for item in body["items"]] == ["standards-cot", "standards-cdm"]

    def test_evidence_endpoint_returns_all_without_signals(self):
        response = client.post("/v1/buyers/evidence", json={})
        assert response.status_code == 200
        assert response.json()["item_count"] == 9

    def test_evidence_endpoint_rejects_unknown_signal(self):
        response = client.post("/v1/buyers/evidence", json={"signals": ["nope"]})
        assert response.status_code == 422


class TestEvidenceInBrief:
    def test_brief_includes_evidence_for_selected_signals(self):
        brief = build_buyer_brief("ssa-cells", ["standards"], version="0.18.0")
        markdown = brief["markdown"]
        assert "## Evidence behind your signals" in markdown
        assert "CoT v2.0 XML formatter exposed as CLI and API" in markdown
        assert "Boundary: Message formatting only" in markdown
        assert "Server-side aggregation of public feeds" not in markdown

    def test_brief_includes_all_evidence_when_no_signals(self):
        brief = build_buyer_brief("ssa-cells", [], version="0.18.0")
        markdown = brief["markdown"]
        assert "## Evidence behind your signals" in markdown
        assert "Self-contained browser console" in markdown
        assert "Deterministic evaluation and benchmark scripts" in markdown
