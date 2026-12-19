"""Tests for buyer-fit (ICP) profiles and contract-growth metrics."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from apex_isr.api import app
from apex_isr.growth import (
    BUYER_SIGNALS,
    GROWTH_MEASURES,
    ICPS,
    ContractSpan,
    ContractViolation,
    annualise,
    compound_growth_rate,
    contract_start_growth,
    get_icp,
    get_measure,
    growth_rates,
    growth_report,
    match_profiles,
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

    def test_every_profile_has_buyer_motion_fields(self):
        for icp in ICPS:
            assert isinstance(icp.triggers, tuple) and len(icp.triggers) >= 2
            assert all(isinstance(item, str) and item.strip() for item in icp.triggers)
            assert isinstance(icp.evaluation, tuple) and len(icp.evaluation) >= 3
            assert all("→" in item and item.strip() for item in icp.evaluation)
            assert isinstance(icp.expansion_playbook, tuple) and len(icp.expansion_playbook) >= 2
            assert all(isinstance(item, str) and item.strip() for item in icp.expansion_playbook)
            assert isinstance(icp.disqualifier, str) and icp.disqualifier.strip()
            assert "classified" in icp.disqualifier.lower()

    def test_get_icp_returns_known_and_none_for_unknown(self):
        assert get_icp("ssa-cells") == ICPS[0]
        assert get_icp("not-a-real-profile") is None

    def test_fit_signals_reference_the_signal_registry(self):
        signal_ids = {signal.id for signal in BUYER_SIGNALS}
        assert len(signal_ids) == len(BUYER_SIGNALS) >= 5
        for icp in ICPS:
            assert isinstance(icp.fit_signals, tuple) and len(icp.fit_signals) >= 2
            assert len(set(icp.fit_signals)) == len(icp.fit_signals)
            assert set(icp.fit_signals) <= signal_ids


class TestBuyerMatch:
    def test_every_signal_has_label_and_detail(self):
        for signal in BUYER_SIGNALS:
            assert re.fullmatch(r"[a-z0-9-]+", signal.id)
            assert signal.label and signal.detail

    def test_empty_selection_returns_declared_profiles_without_ranking(self):
        matches = match_profiles([])
        assert [match.profile_id for match in matches] == [icp.id for icp in ICPS]
        assert all(match.matched_count == 0 and match.coverage is None for match in matches)

    def test_selection_ranks_by_matched_signal_count_then_priority(self):
        matches = match_profiles(["offline", "standards"])
        assert [match.profile_id for match in matches] == [
            "ssa-cells",
            "fusion-integrators",
            "research-labs",
            "site-risk",
        ]
        assert matches[0].matched == ("offline", "standards")
        assert matches[0].coverage == Decimal(1)
        assert matches[2].matched == ("offline",)
        assert matches[2].coverage == Decimal("0.5")
        assert matches[3].matched_count == 0
        assert matches[3].coverage == Decimal(0)

    def test_single_signal_picks_the_site_risk_profile(self):
        matches = match_profiles(["live-feeds"])
        assert matches[0].profile_id == "site-risk"
        assert matches[0].matched_count == 1

    def test_duplicate_and_unknown_signals(self):
        deduped = match_profiles(["offline", "offline"])
        assert deduped[0].matched == ("offline",)
        with pytest.raises(ValueError):
            match_profiles(["nope"])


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
        assert [milestone.days for milestone in report.milestones] == [30, 60, 90, 180, 365]
        assert all(milestone.share is None for milestone in report.milestones)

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
        # 17 reaches within 30 days; 31 only after 60; 3 customers in denominator
        by_day = {milestone.days: milestone for milestone in report.milestones}
        assert by_day[30].customers == 1
        assert by_day[30].share == Decimal(1) / Decimal(3)
        assert by_day[60].customers == 2
        assert by_day[60].share == Decimal(2) / Decimal(3)
        assert by_day[365].customers == 2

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


# ── Contract-start growth series ─────────────────────────────────────────────


def _spans_for_series() -> list[ContractSpan]:
    return [
        ContractSpan("a", "a1", datetime(2025, 10, 1), None),
        ContractSpan("b", "b1", datetime(2025, 12, 1), None),
        ContractSpan("a", "a2", datetime(2026, 1, 15), None),
        ContractSpan("b", "b2", datetime(2026, 2, 1), None),
        ContractSpan("c", "c1", datetime(2026, 3, 1), None),
        ContractSpan("c", "c2", datetime(2026, 6, 1), None),
        ContractSpan("c", "c3", datetime(2026, 8, 1), None),
        ContractSpan("d", "d1", datetime(2026, 9, 1), None),
    ]


class TestContractStartGrowth:
    def test_yearly_series_from_spans(self):
        series = contract_start_growth(_spans_for_series(), as_of=_dt(31, 12), period="year")
        assert series.period == "year"
        assert series.periods_per_year == 1
        assert [point.period_start for point in series.points] == [
            datetime(2025, 1, 1),
            datetime(2026, 1, 1),
        ]
        assert [point.contracts_started for point in series.points] == [2, 6]
        assert series.growth.rates == (Decimal(2),)
        assert series.growth.latest_rate == Decimal(2)
        assert series.growth.compound_rate == Decimal(2)
        assert series.growth.annualised_rate == Decimal(2)

    def test_quarterly_series_includes_gap_periods(self):
        series = contract_start_growth(_spans_for_series(), as_of=_dt(31, 12), period="quarter")
        assert [point.period_start for point in series.points] == [
            datetime(2025, 10, 1),
            datetime(2026, 1, 1),
            datetime(2026, 4, 1),
            datetime(2026, 7, 1),
            datetime(2026, 10, 1),
        ]
        assert [point.contracts_started for point in series.points] == [2, 3, 1, 2, 0]
        assert series.growth.rates == (
            Decimal("0.5"),
            Decimal(-2) / Decimal(3),
            Decimal(1),
            Decimal(-1),
        )
        assert series.growth.latest_rate == Decimal(-1)
        assert series.growth.compound_rate == Decimal(-1)
        assert series.growth.annualised_rate == Decimal(-1)

    def test_monthly_series_and_zero_previous_is_undefined(self):
        series = contract_start_growth(
            [
                ContractSpan("a", "a1", datetime(2024, 1, 1), None),
                ContractSpan("a", "a2", datetime(2024, 3, 5), None),
            ],
            as_of=datetime(2024, 3, 31),
            period="month",
        )
        assert [point.period_start for point in series.points] == [
            datetime(2024, 1, 1),
            datetime(2024, 2, 1),
            datetime(2024, 3, 1),
        ]
        assert [point.contracts_started for point in series.points] == [1, 0, 1]
        assert series.growth.rates == (Decimal(-1), None)
        assert series.growth.latest_rate is None
        assert series.growth.compound_rate == Decimal(0)
        assert series.growth.annualised_rate == Decimal(0)

    def test_empty_spans_returns_empty_series(self):
        series = contract_start_growth([], as_of=_dt(31, 12), period="year")
        assert series.points == ()
        assert series.growth.rates == ()
        assert series.growth.latest_rate is None
        assert series.growth.compound_rate is None

    def test_invalid_period_is_rejected(self):
        with pytest.raises(ValueError):
            contract_start_growth([], as_of=_dt(31, 12), period="week")

    def test_invalid_span_window_is_rejected(self):
        with pytest.raises(ContractViolation):
            contract_start_growth(
                [ContractSpan("a", "a1", datetime(2027, 1, 1), None)],
                as_of=_dt(31, 12),
            )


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
        first = body["icps"][0]
        assert len(first["triggers"]) >= 2
        assert len(first["evaluation"]) >= 3
        assert all("→" in item for item in first["evaluation"])
        assert len(first["expansion_playbook"]) >= 2
        assert first["disqualifier"].startswith("Not for")
        assert [signal["id"] for signal in body["signals"]] == [signal.id for signal in BUYER_SIGNALS]
        assert isinstance(first["fit_signals"], list) and len(first["fit_signals"]) >= 2

    def test_buyer_match_endpoint_ranks_profiles(self, client):
        response = client.post("/v1/buyers/match", json={"signals": ["live-feeds"]})
        assert response.status_code == 200
        body = response.json()
        assert body["best_profile_id"] == "site-risk"
        assert body["matches"][0]["profile_id"] == "site-risk"
        assert body["matches"][0]["matched"] == ["live-feeds"]
        assert body["matches"][0]["matched_count"] == 1
        assert body["matches"][0]["coverage"] == pytest.approx(1.0)

    def test_buyer_match_endpoint_rejects_unknown_signal(self, client):
        response = client.post("/v1/buyers/match", json={"signals": ["not-a-signal"]})
        assert response.status_code == 422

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
        milestones = {item["days"]: item for item in parallel["milestones"]}
        assert list(milestones) == [30, 60, 90, 180, 365]
        assert milestones[30]["customers"] == 0
        assert milestones[90]["customers"] == 1
        assert milestones[90]["share"] == pytest.approx(0.25)
        assert milestones[180]["customers"] == 3
        assert milestones[180]["share"] == pytest.approx(0.75)
        assert milestones[365]["share"] == pytest.approx(0.75)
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

    def test_growth_analyze_derives_contract_start_growth(self, client):
        payload = {
            "as_of": "2026-12-31T00:00:00",
            "spans": ILLUSTRATIVE_SPANS,
            "counts": [6, 9, 14, 22],
            "period": "year",
        }
        response = client.post("/v1/growth/analyze", json=payload)
        assert response.status_code == 200
        body = response.json()
        contract_growth = body["contract_growth"]
        assert contract_growth["period"] == "year"
        assert contract_growth["periods_per_year"] == 1
        assert [point["contracts_started"] for point in contract_growth["points"]] == [2, 6]
        assert [point["period_start"] for point in contract_growth["points"]] == [
            "2025-01-01T00:00:00",
            "2026-01-01T00:00:00",
        ]
        assert contract_growth["latest_rate"] == pytest.approx(2)
        assert contract_growth["compound_rate"] == pytest.approx(2)
        assert contract_growth["annualised_rate"] == pytest.approx(2)

    def test_growth_analyze_without_period_omits_contract_growth(self, client):
        response = client.post(
            "/v1/growth/analyze",
            json={"as_of": "2026-12-31T00:00:00", "spans": ILLUSTRATIVE_SPANS, "counts": [1, 2]},
        )
        assert response.status_code == 200
        assert response.json()["contract_growth"] is None

    def test_growth_analyze_rejects_unknown_period(self, client):
        response = client.post(
            "/v1/growth/analyze",
            json={"as_of": "2026-12-31T00:00:00", "spans": [], "counts": [], "period": "week"},
        )
        assert response.status_code == 422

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
