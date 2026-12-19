"""Tests for buyer-fit (ICP) profiles and contract-growth metrics."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from apex_isr.api import app
from apex_isr.growth import (
    GROWTH_MEASURES,
    ICPS,
    ContractSpan,
    ContractViolation,
    annualise,
    compound_growth_rate,
    get_icp,
    get_measure,
    growth_rates,
    growth_report,
    time_to_parallel_contracts,
)


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def _dt(day: int, month: int = 1, year: int = 2026) -> datetime:
    return datetime(year, month, day)


# ── Registry checks ─────────────────────────────────────────────────────────


class TestICPRegistry:
    def test_primary_wedge_is_first(self):
        assert ICPS[0].id == "ssa-cells"
        assert ICPS[0].priority == "primary"
        assert ICPS[0].parallel_contracts is True

    def test_ids_unique_and_slugged(self):
        ids = [icp.id for icp in ICPS]
        assert len(ids) == len(set(ids))
        for icp_id in ids:
            assert re.fullmatch(r"[a-z0-9-]+", icp_id)

    def test_every_profile_is_complete_and_grounded(self):
        for icp in ICPS:
            assert icp.name and icp.who and icp.job and icp.pain
            assert icp.first_value and icp.entry
            assert isinstance(icp.proof, tuple)
            assert len(icp.proof) >= 3
            assert all(isinstance(item, str) and item.strip() for item in icp.proof)

    def test_parallel_flags_cover_both_value_modes(self):
        flags = [icp.parallel_contracts for icp in ICPS]
        assert True in flags and False in flags

    def test_get_icp_returns_known_and_none_for_unknown(self):
        assert get_icp("ssa-cells") == ICPS[0]
        assert get_icp("not-a-real-profile") is None


class TestGrowthMeasures:
    def test_two_measures_with_stable_ids(self):
        assert tuple(measure.id for measure in GROWTH_MEASURES) == (
            "time_to_parallel_contracts",
            "growth_rate",
        )

    def test_every_measure_has_definitions(self):
        for measure in GROWTH_MEASURES:
            assert measure.name and measure.unit and measure.definition
            assert measure.formula and measure.edge_case

    def test_get_measure_returns_known_and_none_for_unknown(self):
        assert get_measure("growth_rate") == GROWTH_MEASURES[1]
        assert get_measure("nope") is None


# ── Time to parallel contracts ──────────────────────────────────────────────


class TestParallelContractMetrics:
    def test_empty_input_has_no_metrics(self):
        report = time_to_parallel_contracts([], as_of=_dt(31, 12))
        assert report.customers == 0
        assert report.reached == 0
        assert report.share_reached is None
        assert report.median_days is None
        assert report.p25_days is None
        assert report.p75_days is None
        assert report.entries == ()

    def test_single_contract_never_reaches_parallel(self):
        spans = [ContractSpan("alpha", "c1", _dt(1), None)]
        report = time_to_parallel_contracts(spans, as_of=_dt(31, 12))
        assert report.customers == 1
        assert report.reached == 0
        assert report.share_reached == Decimal(0)
        assert report.median_days is None
        assert report.entries[0].time_to_parallel_days is None

    def test_overlap_uses_exact_days_and_half_open_endpoints(self):
        as_of = _dt(31, 12)
        spans = [
            ContractSpan("a", "c1", _dt(1), _dt(1, 3)),
            ContractSpan("a", "c2", _dt(1, 2), None),
            ContractSpan("b", "c1", _dt(1), _dt(1, 2)),
            # starts exactly when b's first contract ends: not parallel
            ContractSpan("b", "c2", _dt(1, 2), _dt(1, 3)),
            ContractSpan("c", "c1", _dt(15), _dt(15, 2)),
            ContractSpan("c", "c2", _dt(1, 2), None),
        ]
        report = time_to_parallel_contracts(spans, as_of=as_of)
        assert report.customers == 3
        assert report.reached == 2
        assert report.share_reached == Decimal(2) / Decimal(3)
        by_customer = {entry.customer_id: entry for entry in report.entries}
        assert by_customer["a"].parallel_at == _dt(1, 2)
        assert by_customer["a"].time_to_parallel_days == Decimal(31)
        assert by_customer["b"].time_to_parallel_days is None
        assert by_customer["c"].time_to_parallel_days == Decimal(17)
        # values [31, 17] -> median 24, p25 nearest-rank = 17, p75 = 31
        assert report.median_days == Decimal(24)
        assert report.p25_days == Decimal(17)
        assert report.p75_days == Decimal(31)

    def test_open_ended_contract_is_active_until_as_of(self):
        spans = [
            ContractSpan("a", "c1", _dt(1), None),
            ContractSpan("a", "c2", _dt(10), None),
        ]
        report = time_to_parallel_contracts(spans, as_of=_dt(31, 12))
        assert report.entries[0].time_to_parallel_days == Decimal(9)

    def test_earliest_parallel_start_wins_with_unsorted_spans(self):
        spans = [
            ContractSpan("a", "c3", _dt(10), None),
            ContractSpan("a", "c1", _dt(1), _dt(20)),
            ContractSpan("a", "c2", _dt(5), None),
        ]
        report = time_to_parallel_contracts(spans, as_of=_dt(31, 12))
        assert report.entries[0].parallel_at == _dt(5)
        assert report.entries[0].time_to_parallel_days == Decimal(4)
        assert report.entries[0].contracts == 3

    def test_duplicate_start_is_zero_days(self):
        spans = [
            ContractSpan("a", "c1", _dt(1), None),
            ContractSpan("a", "c2", _dt(1), None),
        ]
        report = time_to_parallel_contracts(spans, as_of=_dt(31, 12))
        assert report.entries[0].time_to_parallel_days == Decimal(0)
        assert report.share_reached == Decimal(1)

    def test_customer_starting_in_future_is_rejected(self):
        spans = [ContractSpan("a", "c1", datetime(2027, 1, 1), None)]
        with pytest.raises(ContractViolation):
            time_to_parallel_contracts(spans, as_of=_dt(31, 12))

    def test_reversed_window_is_rejected(self):
        with pytest.raises(ContractViolation):
            ContractSpan("a", "c1", _dt(2), _dt(1))

    def test_timezone_aware_datetimes_are_rejected(self):
        from datetime import timezone

        with pytest.raises(ContractViolation):
            ContractSpan("a", "c1", datetime(2026, 1, 1, tzinfo=timezone.utc), None)

    def test_as_of_must_be_naive(self):
        from datetime import timezone

        with pytest.raises(ContractViolation):
            time_to_parallel_contracts([], as_of=datetime(2026, 12, 31, tzinfo=timezone.utc))


# ── Growth rates ────────────────────────────────────────────────────────────


class TestGrowthRates:
    def test_period_over_period_rates(self):
        assert growth_rates([10, 15, 12]) == (Decimal("0.5"), Decimal("-0.2"))

    def test_zero_previous_count_is_undefined_not_100_percent(self):
        assert growth_rates([0, 5, 10]) == (None, Decimal(1))

    def test_single_count_has_no_rates(self):
        assert growth_rates([7]) == ()
        assert growth_rates([]) == ()

    def test_compound_growth(self):
        assert compound_growth_rate([10, 40]) == Decimal(3)
        assert compound_growth_rate([4, 8, 16]) == Decimal(1)
        assert compound_growth_rate([7]) is None
        assert compound_growth_rate([0, 5]) is None

    def test_annualise(self):
        assert annualise(Decimal("0.1"), 2) == Decimal("0.21")

    def test_growth_report_combines_rates(self):
        report = growth_report([6, 9, 14, 22], periods_per_year=1)
        assert len(report.rates) == 3
        assert report.latest_rate == (Decimal(22) - Decimal(14)) / Decimal(14)
        assert report.compound_rate == pytest.approx((Decimal(22) / Decimal(6)) ** (Decimal(1) / Decimal(3)) - 1)

    @pytest.mark.parametrize("bad", [True, 1.5, -1, "3", None])
    def test_invalid_counts_raise(self, bad):
        with pytest.raises((TypeError, ValueError)):
            growth_rates([3, bad])

    @pytest.mark.parametrize("bad", [0, -4, True, 1.5])
    def test_invalid_periods_per_year_raise(self, bad):
        with pytest.raises((TypeError, ValueError)):
            growth_report([1, 2], periods_per_year=bad)


# ── API surface ─────────────────────────────────────────────────────────────

ILLUSTRATIVE_SPANS = [
    {"customer_id": "Customer A", "contract_id": "A-1", "started_at": "2025-10-01T00:00:00", "ended_at": "2026-04-01T00:00:00"},
    {"customer_id": "Customer A", "contract_id": "A-2", "started_at": "2026-01-15T00:00:00", "ended_at": None},
    {"customer_id": "Customer B", "contract_id": "B-1", "started_at": "2025-12-01T00:00:00", "ended_at": "2026-05-01T00:00:00"},
    {"customer_id": "Customer B", "contract_id": "B-2", "started_at": "2026-02-01T00:00:00", "ended_at": None},
    {"customer_id": "Customer C", "contract_id": "C-1", "started_at": "2026-03-01T00:00:00", "ended_at": "2026-06-01T00:00:00"},
    {"customer_id": "Customer C", "contract_id": "C-2", "started_at": "2026-06-01T00:00:00", "ended_at": "2026-09-01T00:00:00"},
    {"customer_id": "Customer C", "contract_id": "C-3", "started_at": "2026-08-01T00:00:00", "ended_at": "2026-12-01T00:00:00"},
    {"customer_id": "Customer D", "contract_id": "D-1", "started_at": "2026-09-01T00:00:00", "ended_at": None},
]


class TestGrowthApi:
    def test_buyers_endpoint_lists_profiles_and_measures(self, client):
        response = client.get("/v1/buyers")
        assert response.status_code == 200
        body = response.json()
        assert [item["id"] for item in body["icps"]] == [icp.id for icp in ICPS]
        assert body["icps"][0]["priority"] == "primary"
        assert len(body["icps"][0]["proof"]) >= 3
        assert [item["id"] for item in body["measures"]] == [m.id for m in GROWTH_MEASURES]

    def test_growth_analyze_illustrative_scenario(self, client):
        payload = {
            "as_of": "2026-12-31T00:00:00",
            "spans": ILLUSTRATIVE_SPANS,
            "counts": [6, 9, 14, 22],
            "periods_per_year": 1,
        }
        response = client.post("/v1/growth/analyze", json=payload)
        assert response.status_code == 200
        body = response.json()
        parallel = body["parallel_contracts"]
        assert parallel["customers"] == 4
        assert parallel["reached"] == 3
        assert parallel["share_reached"] == pytest.approx(0.75)
        assert parallel["median_days"] == pytest.approx(106)
        assert parallel["p25_days"] == pytest.approx(62)
        assert parallel["p75_days"] == pytest.approx(153)
        growth = body["growth"]
        assert growth["rates"][0] == pytest.approx(0.5)
        assert growth["rates"][2] == pytest.approx((22 - 14) / 14)
        assert growth["latest_rate"] == pytest.approx((22 - 14) / 14)
        assert growth["compound_rate"] == pytest.approx((22 / 6) ** (1 / 3) - 1)
        assert growth["annualised_rate"] == pytest.approx(growth["compound_rate"])
        entries = {entry["customer_id"]: entry for entry in parallel["entries"]}
        assert entries["Customer A"]["time_to_parallel_days"] == pytest.approx(106)
        assert entries["Customer B"]["time_to_parallel_days"] == pytest.approx(62)
        assert entries["Customer C"]["time_to_parallel_days"] == pytest.approx(153)
        assert entries["Customer D"]["time_to_parallel_days"] is None

    def test_growth_analyze_accepts_z_suffix_and_no_counts(self, client):
        response = client.post(
            "/v1/growth/analyze",
            json={
                "as_of": "2026-12-31T00:00:00Z",
                "spans": [{"customer_id": "A", "contract_id": "1", "started_at": "2026-01-01T00:00:00Z"}],
                "counts": [],
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["parallel_contracts"]["customers"] == 1
        assert body["growth"]["rates"] == []
        assert body["growth"]["latest_rate"] is None
        assert body["growth"]["annualised_rate"] is None

    def test_growth_analyze_rejects_bad_windows_and_counts(self, client):
        bad_span = {
            "as_of": "2026-12-31T00:00:00",
            "spans": [
                {
                    "customer_id": "A",
                    "contract_id": "1",
                    "started_at": "2026-02-01T00:00:00",
                    "ended_at": "2026-01-01T00:00:00",
                }
            ],
            "counts": [1],
        }
        response = client.post("/v1/growth/analyze", json=bad_span)
        assert response.status_code == 422

        bad_counts = {
            "as_of": "2026-12-31T00:00:00",
            "spans": [],
            "counts": [3, -1],
        }
        response = client.post("/v1/growth/analyze", json=bad_counts)
        assert response.status_code == 422
