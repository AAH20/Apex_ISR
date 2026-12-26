"""Tests for per-cohort adoption milestone shares."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from apex_isr.api import app
from apex_isr.growth import ContractSpan, parallel_cohorts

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


class TestCohortMilestones:
    def test_yearly_cohort_milestones_use_cohort_denominator(self):
        report = parallel_cohorts(_spans(), as_of=_dt(31, 12), period="year")
        first, second = report.cohorts
        assert [m.days for m in first.milestones] == [30, 60, 90, 180, 365]
        assert [(m.customers, m.share) for m in first.milestones] == [
            (0, Decimal(0)),
            (0, Decimal(0)),
            (1, Decimal("0.5")),
            (2, Decimal(1)),
            (2, Decimal(1)),
        ]
        assert [(m.customers, m.share) for m in second.milestones] == [
            (0, Decimal(0)),
            (0, Decimal(0)),
            (0, Decimal(0)),
            (1, Decimal("0.5")),
            (1, Decimal("0.5")),
        ]

    def test_young_cohort_with_unreached_customer_stays_in_denominator(self):
        report = parallel_cohorts(_spans(), as_of=_dt(31, 12), period="quarter")
        by_start = {cohort.period_start: cohort for cohort in report.cohorts}
        q1 = by_start[datetime(2026, 1, 1)]
        assert [(m.customers, m.share) for m in q1.milestones] == [
            (0, Decimal(0)),
            (0, Decimal(0)),
            (0, Decimal(0)),
            (1, Decimal(1)),
            (1, Decimal(1)),
        ]
        q3 = by_start[datetime(2026, 7, 1)]
        assert q3.customers == 1
        assert all(m.customers == 0 for m in q3.milestones)
        assert all(m.share == Decimal(0) for m in q3.milestones)


class TestCohortMilestonesApi:
    def test_analyze_serializes_cohort_milestones(self):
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
        cohorts = response.json()["cohorts"]["cohorts"]
        first = cohorts[0]["milestones"]
        assert [m["days"] for m in first] == [30, 60, 90, 180, 365]
        assert first[2]["customers"] == 1
        assert first[2]["share"] == pytest.approx(0.5)
        assert cohorts[1]["milestones"][3]["customers"] == 1
        assert cohorts[1]["milestones"][3]["share"] == pytest.approx(0.5)
        assert cohorts[1]["milestones"][0]["share"] == pytest.approx(0.0)
