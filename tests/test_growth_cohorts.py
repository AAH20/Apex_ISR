"""Tests for parallel-contract distribution and first-contract cohorts."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from apex_isr.api import app
from apex_isr.growth import (
    ContractSpan,
    parallel_cohorts,
    time_to_parallel_contracts,
)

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


class TestParallelDistribution:
    def test_illustrative_buckets_include_not_reached(self):
        report = time_to_parallel_contracts(_spans(), as_of=_dt(31, 12))
        assert [(bucket.label, bucket.customers) for bucket in report.distribution] == [
            ("≤30 d", 0),
            (">30–90 d", 1),
            (">90–180 d", 2),
            (">180–365 d", 0),
            (">365 d", 0),
            ("Not reached", 1),
        ]
        assert [bucket.share for bucket in report.distribution] == [
            Decimal(0),
            Decimal("0.25"),
            Decimal("0.5"),
            Decimal(0),
            Decimal(0),
            Decimal("0.25"),
        ]

    def test_empty_portfolio_has_null_shares(self):
        report = time_to_parallel_contracts([], as_of=_dt(31, 12))
        assert len(report.distribution) == 6
        assert all(bucket.customers == 0 for bucket in report.distribution)
        assert all(bucket.share is None for bucket in report.distribution)


class TestParallelCohorts:
    def test_quarterly_cohorts_group_by_first_contract_start(self):
        report = parallel_cohorts(_spans(), as_of=_dt(31, 12), period="quarter")
        assert report.period == "quarter"
        assert [cohort.period_start for cohort in report.cohorts] == [
            datetime(2025, 10, 1),
            datetime(2026, 1, 1),
            datetime(2026, 7, 1),
        ]
        assert [
            (c.customers, c.contracts, c.reached, c.share_reached, c.median_days)
            for c in report.cohorts
        ] == [
            (2, 4, 2, Decimal(1), Decimal(84)),
            (1, 3, 1, Decimal(1), Decimal(153)),
            (1, 1, 0, Decimal(0), None),
        ]

    def test_yearly_cohorts_include_unreached_customer_in_denominator(self):
        report = parallel_cohorts(_spans(), as_of=_dt(31, 12), period="year")
        assert [cohort.period_start for cohort in report.cohorts] == [
            datetime(2025, 1, 1),
            datetime(2026, 1, 1),
        ]
        assert [
            (c.customers, c.contracts, c.reached, c.share_reached, c.median_days)
            for c in report.cohorts
        ] == [
            (2, 4, 2, Decimal(1), Decimal(84)),
            (2, 4, 1, Decimal("0.5"), Decimal(153)),
        ]

    def test_empty_spans_return_empty_cohorts(self):
        report = parallel_cohorts([], as_of=_dt(31, 12), period="quarter")
        assert report.cohorts == ()

    def test_invalid_period_is_rejected(self):
        with pytest.raises(ValueError):
            parallel_cohorts(_spans(), as_of=_dt(31, 12), period="week")


class TestCohortsApi:
    def test_analyze_returns_distribution_and_cohorts(self):
        response = client.post(
            "/v1/growth/analyze",
            json={
                "as_of": "2026-12-31T00:00:00",
                "spans": _spans_payload(),
                "counts": [1, 2],
                "period": "quarter",
            },
        )
        assert response.status_code == 200
        body = response.json()
        distribution = body["parallel_contracts"]["distribution"]
        assert distribution[-1] == {
            "label": "Not reached",
            "customers": 1,
            "share": pytest.approx(0.25),
        }
        cohorts = body["cohorts"]
        assert cohorts["period"] == "quarter"
        assert [cohort["period_start"] for cohort in cohorts["cohorts"]] == [
            "2025-10-01T00:00:00",
            "2026-01-01T00:00:00",
            "2026-07-01T00:00:00",
        ]
        assert cohorts["cohorts"][0]["customers"] == 2
        assert cohorts["cohorts"][0]["contracts"] == 4
        assert cohorts["cohorts"][0]["median_days"] == pytest.approx(84)
        assert cohorts["cohorts"][2]["median_days"] is None

    def test_analyze_without_period_omits_cohorts(self):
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
        assert body["contract_growth"] is None
        assert body["cohorts"] is None
