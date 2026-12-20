"""Signal-driven evaluation runbook grounded in shipped commands and surfaces."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from apex_isr.api import app
from apex_isr.growth import BUYER_SIGNALS, build_buyer_brief, build_evaluation_runbook

client = TestClient(app)

CORE_IDS = [
    "setup",
    "baseline",
    "serve",
    "fit-context",
    "growth-workbench",
    "buyer-brief",
    "decision",
]
SIGNAL_IDS = {
    "offline": "offline-console",
    "standards": "standards-outputs",
    "embed": "integration-surfaces",
    "live-feeds": "live-public-feeds",
    "multi-site": "second-site",
    "research": "numerical-evidence",
}


class TestEvaluationRunbook:
    def test_core_runbook_without_signals(self):
        runbook = build_evaluation_runbook([], version="0.17.0")
        assert runbook["selected_signals"] == []
        assert runbook["version"] == "0.17.0"
        assert [step["id"] for step in runbook["steps"]] == CORE_IDS
        assert runbook["step_count"] == len(CORE_IDS)
        assert all(step["scope"] == "core" for step in runbook["steps"])
        for step in runbook["steps"]:
            assert step["title"] and step["detail"] and step["done_when"]
            assert isinstance(step["commands"], list)
            assert step["focus_signals"] == []
        by_id = {step["id"]: step for step in runbook["steps"]}
        assert "git clone https://github.com/AAH20/Apex_ISR.git" in by_id["setup"]["commands"][0]
        assert "pytest -q" in by_id["baseline"]["commands"]
        assert "apex-isr serve --host 127.0.0.1 --port 8000" in by_id["serve"]["commands"]
        assert any("/v1/buyers" in command for command in by_id["fit-context"]["commands"])
        assert any("/v1/buyers/brief" in command for command in by_id["buyer-brief"]["commands"])
        assert "not a support plan" in by_id["decision"]["detail"].lower()

    def test_every_buyer_signal_has_a_tailored_step(self):
        assert set(SIGNAL_IDS) == {signal.id for signal in BUYER_SIGNALS}
        for signal_id, step_id in SIGNAL_IDS.items():
            runbook = build_evaluation_runbook([signal_id], version="0.17.0")
            assert runbook["step_count"] == len(CORE_IDS) + 1
            assert runbook["selected_signals"] == [signal_id]
            optional = [step for step in runbook["steps"] if step["scope"] == "signal"]
            assert [step["id"] for step in optional] == [step_id]
            assert optional[0]["focus_signals"] == [signal_id]

    def test_optional_steps_follow_signal_registry_order(self):
        runbook = build_evaluation_runbook(["research", "offline", "standards"], version="0.17.0")
        ids = [step["id"] for step in runbook["steps"]]
        assert ids == [
            "setup",
            "baseline",
            "serve",
            "fit-context",
            "offline-console",
            "standards-outputs",
            "numerical-evidence",
            "growth-workbench",
            "buyer-brief",
            "decision",
        ]
        assert runbook["selected_signals"] == ["research", "offline", "standards"]

    def test_selected_signals_are_deduplicated(self):
        runbook = build_evaluation_runbook(["offline", "offline"], version="0.17.0")
        assert runbook["selected_signals"] == ["offline"]
        assert runbook["step_count"] == len(CORE_IDS) + 1
        assert [step["id"] for step in runbook["steps"] if step["scope"] == "signal"] == [
            "offline-console"
        ]

    def test_unknown_signal_is_rejected(self):
        with pytest.raises(ValueError):
            build_evaluation_runbook(["not-a-signal"], version="0.17.0")

    def test_buyer_brief_command_carries_selected_signals(self):
        runbook = build_evaluation_runbook(["offline", "standards"], version="0.17.0")
        brief_step = next(step for step in runbook["steps"] if step["id"] == "buyer-brief")
        command = brief_step["commands"][0]
        payload = command.split("-d '", 1)[1].rsplit("'", 1)[0]
        assert json.loads(payload) == {
            "profile_id": "ssa-cells",
            "signals": ["offline", "standards"],
        }

    def test_signal_steps_reference_shipped_surfaces(self):
        runbook = build_evaluation_runbook(list(SIGNAL_IDS), version="0.17.0")
        by_id = {step["id"]: step for step in runbook["steps"]}
        assert "apex-isr cot --uid TRK-1 --lat 30 --lon 31 --callsign EAGLE" in by_id[
            "standards-outputs"
        ]["commands"]
        assert any("apex-isr mcp" == command for command in by_id["integration-surfaces"]["commands"])
        assert any("/v1/live/hazards" in command for command in by_id["live-public-feeds"]["commands"])
        assert any("/v1/live/aviation" in command for command in by_id["second-site"]["commands"])
        assert any("tests/test_vallado.py" in command for command in by_id["numerical-evidence"]["commands"])


class TestEvaluationRunbookApi:
    def test_runbook_endpoint_returns_steps(self):
        response = client.post("/v1/buyers/runbook", json={"signals": ["live-feeds"]})
        assert response.status_code == 200
        body = response.json()
        assert body["selected_signals"] == ["live-feeds"]
        assert body["step_count"] == len(CORE_IDS) + 1
        assert any(step["id"] == "live-public-feeds" for step in body["steps"])

    def test_runbook_endpoint_rejects_unknown_signal(self):
        response = client.post("/v1/buyers/runbook", json={"signals": ["nope"]})
        assert response.status_code == 422


class TestRunbookInBrief:
    def test_brief_contains_core_runbook(self):
        brief = build_buyer_brief("ssa-cells", [], version="0.17.0")
        markdown = brief["markdown"]
        assert "## Suggested evaluation runbook" in markdown
        assert "### 1. Install and run the offline baseline" in markdown
        assert "apex-isr serve --host 127.0.0.1 --port 8000" in markdown
        assert "Done when:" in markdown

    def test_brief_tailors_runbook_to_selected_signals(self):
        brief = build_buyer_brief(
            "ssa-cells", ["offline", "standards"], version="0.17.0"
        )
        markdown = brief["markdown"]
        assert "### 6. Inspect standards-shaped outputs" in markdown
        assert "apex-isr cot --uid TRK-1 --lat 30 --lon 31 --callsign EAGLE" in markdown
        assert "Verify the offline console and bundled data" in markdown
        assert "not a support plan" in markdown.lower()
