"""Tests for the additive contract-start growth bridge."""

from __future__ import annotations

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from apex_isr.api import app
from apex_isr.growth import ContractSpan, contract_start_composition

client = TestClient(app)


def _dt(day: int, month: int = 1, year: int = 2026) -> datetime:
    return datetime(year, month, day)


def _spans() -> list[ContractSpan]:
    return [
        ContractSpan("Customer A", "A-1", datetime(2025, 10, 1), datetime(2026, 4, 1)),
        ContractSpan("Customer A", "A-2", datetime(2026, 1, 15), None),
        ContractSpan("Customer B", "B-1", datetime(2025, 12, 1), datetime(2026, 5, 1)),
        ContractSpan("Customer B", "B-2", datetime(2026, 2, 1), None),
        ContractSpan("Customer C", "C-1", datetime(2026, 3, 1), datetime(2026, 6, 1)),
        ContractSpan("Customer C", "C-2", datetime(2026, 6, 1), datetime(2026, 9, 1)),
        ContractSpan("Customer C", "C-3", datetime(2026, 8, 1), datetime(2026, 12, 1)),
        ContractSpan("Customer D", "D-1", datetime(2026, 9, 1), None),
    ]


def _spans_payload() -> list[dict[str, object]]:
    return [
        {
            "customer_id": span.customer_id,
            "contract_id": span.contract_id,
            "started_at": span.started_at.isoformat(),
            "ended_at": span.ended_at.isoformat() if span.ended_at else None,
        }
        for span in _spans()
    ]


class TestStartGrowthBridge:
    def test_yearly_bridge_sums_to_total_change(self):
        report = contract_start_composition(_spans(), as_of=_dt(31, 12), period="year")
        bridge = report.bridge
        assert bridge is not None
        assert bridge.first_period_start == datetime(2025, 1, 1)
        assert bridge.last_period_start == datetime(2026, 1, 1)
        assert bridge.first_total_starts == 2
        assert bridge.last_total_starts == 6
        assert bridge.delta_starts == 4
        assert bridge.new_delta == 0
        assert bridge.parallel_delta == 3
        assert bridge.reengaged_delta == 1
        assert bridge.new_delta + bridge.parallel_delta + bridge.reengaged_delta == bridge.delta_starts
        assert bridge.parallel_share_change == pytest.approx(0.5)

    def test_negative_change_with_null_last_share_has_no_share_change(self):
        report = contract_start_composition(_spans(), as_of=_dt(31, 12), period="quarter")
        bridge = report.bridge
        assert bridge is not None
        assert bridge.delta_starts == -2
        assert bridge.new_delta == -2
        assert bridge.parallel_delta == 0
        assert bridge.reengaged_delta == 0
        assert bridge.parallel_share_change is None

    def test_single_period_has_no_bridge(self):
        spans = [ContractSpan("Solo", "S-1", datetime(2026, 2, 1), None)]
        report = contract_start_composition(spans, as_of=_dt(31, 12), period="year")
        assert len(report.points) == 1
        assert report.bridge is None

    def test_empty_spans_have_no_bridge(self):
        report = contract_start_composition([], as_of=_dt(31, 12), period="year")
        assert report.bridge is None


class TestBridgeApi:
    def test_analyze_serializes_bridge(self):
        response = client.post(
            "/v1/growth/analyze",
            json={
                "as_of": "2026-12-31T00:00:00",
                "spans": _spans_payload(),
                "counts": [1, 2],
                "period": "year",
            },
        )
        assert response.status_code == 200
        bridge = response.json()["start_composition"]["bridge"]
        assert bridge["first_period_start"] == "2025-01-01T00:00:00"
        assert bridge["last_period_start"] == "2026-01-01T00:00:00"
        assert bridge["delta_starts"] == 4
        assert bridge["new_delta"] == 0
        assert bridge["parallel_delta"] == 3
        assert bridge["reengaged_delta"] == 1
        assert bridge["parallel_share_change"] == pytest.approx(0.5)

    def test_analyze_without_period_has_no_bridge(self):
        response = client.post(
            "/v1/growth/analyze",
            json={
                "as_of": "2026-12-31T00:00:00",
                "spans": _spans_payload(),
                "counts": [1, 2],
            },
        )
        assert response.status_code == 200
        assert response.json()["start_composition"] is None
