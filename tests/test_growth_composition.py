"""Tests for contract-start composition: new, parallel and re-engaged starts."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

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


class TestStartComposition:
    def test_yearly_composition_separates_new_parallel_and_reengaged(self):
        report = contract_start_composition(_spans(), as_of=_dt(31, 12), period="year")
        assert report.period == "year"
        assert [point.period_start for point in report.points] == [
            datetime(2025, 1, 1),
            datetime(2026, 1, 1),
        ]
        assert [
            (
                p.new_starts,
                p.parallel_starts,
                p.reengaged_starts,
                p.total_starts,
                p.parallel_share,
            )
            for p in report.points
        ] == [
            (2, 0, 0, 2, Decimal(0)),
            (2, 3, 1, 6, Decimal("0.5")),
        ]
        assert report.new_starts == 4
        assert report.parallel_starts == 3
        assert report.reengaged_starts == 1
        assert report.total_starts == 8
        assert report.parallel_share == Decimal("0.375")

    def test_quarterly_composition_includes_quiet_period_and_boundary_gap(self):
        report = contract_start_composition(_spans(), as_of=_dt(31, 12), period="quarter")
        assert [point.period_start for point in report.points] == [
            datetime(2025, 10, 1),
            datetime(2026, 1, 1),
            datetime(2026, 4, 1),
            datetime(2026, 7, 1),
            datetime(2026, 10, 1),
        ]
        assert [
            (p.new_starts, p.parallel_starts, p.reengaged_starts, p.total_starts)
            for p in report.points
        ] == [
            (2, 0, 0, 2),
            (1, 2, 0, 3),
            (0, 0, 1, 1),
            (1, 1, 0, 2),
            (0, 0, 0, 0),
        ]
        assert report.points[2].reengaged_starts == 1
        assert report.points[2].parallel_starts == 0
        assert report.points[4].parallel_share is None

    def test_empty_spans_return_zero_totals(self):
        report = contract_start_composition([], as_of=_dt(31, 12), period="year")
        assert report.points == ()
        assert report.total_starts == 0
        assert report.new_starts == 0
        assert report.parallel_starts == 0
        assert report.reengaged_starts == 0
        assert report.parallel_share is None

    def test_invalid_period_is_rejected(self):
        with pytest.raises(ValueError):
            contract_start_composition(_spans(), as_of=_dt(31, 12), period="week")


class TestCompositionApi:
    def test_analyze_returns_start_composition_when_period_set(self):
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
        body = response.json()
        composition = body["start_composition"]
        assert composition["period"] == "year"
        assert composition["total_starts"] == 8
        assert composition["new_starts"] == 4
        assert composition["parallel_starts"] == 3
        assert composition["reengaged_starts"] == 1
        assert composition["parallel_share"] == pytest.approx(0.375)
        assert [point["period_start"] for point in composition["points"]] == [
            "2025-01-01T00:00:00",
            "2026-01-01T00:00:00",
        ]
        assert composition["points"][1]["parallel_share"] == pytest.approx(0.5)

    def test_analyze_without_period_omits_start_composition(self):
        response = client.post(
            "/v1/growth/analyze",
            json={
                "as_of": "2026-12-31T00:00:00",
                "spans": _spans_payload(),
                "counts": [1, 2],
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["start_composition"] is None
        assert body["cohorts"] is None
        assert body["contract_growth"] is None
