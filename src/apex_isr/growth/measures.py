"""Definitions of the two contract-growth measures shown in the console."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GrowthMeasure:
    """One measured definition, including how edge cases are handled."""

    id: str
    name: str
    unit: str
    definition: str
    formula: str
    edge_case: str

    def __post_init__(self) -> None:
        for field_name in ("id", "name", "unit", "definition", "formula", "edge_case"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"growth measure requires {field_name}")


GROWTH_MEASURES: tuple[GrowthMeasure, ...] = (
    GrowthMeasure(
        id="time_to_parallel_contracts",
        name="Time to parallel contracts",
        unit="days",
        definition=(
            "Days from a customer's first contract start to the first start of another "
            "contract while an earlier contract is still active. A contract with no end "
            "date is active through the as-of date."
        ),
        formula=(
            "parallel_at - first_started_at; report the median and nearest-rank p25/p75 "
            "over customers that reached parallel contracts. share_reached = reached / all customers. "
            "Adoption milestones report the share of all customers reaching parallel within "
            "30, 60, 90, 180 and 365 days. The distribution reports the same denominator "
            "across ≤30, >30–90, >90–180, >180–365, >365 and Not reached buckets. Start "
            "cohorts group customers by the month, quarter or year of their first contract, "
            "with share = reached / cohort customers and the median over reached customers."
        ),
        edge_case=(
            "Windows are half-open [started_at, ended_at): a new contract starting exactly "
            "when the previous one ends is not parallel. Customers that never overlap stay "
            "in the share denominator but are excluded from timing quantiles. Cohorts "
            "without customers are omitted. No customers produces null metrics."
        ),
    ),
    GrowthMeasure(
        id="growth_rate",
        name="Growth rate",
        unit="percent per period",
        definition=(
            "Period-over-period growth of a non-negative count series such as contracts "
            "started per period, active contracts or customers, plus the compound rate "
            "across the whole series. The workbench can derive contract starts per "
            "calendar month, quarter or year directly from the same contract spans, and "
            "classify each derived start as new, parallel expansion or re-engaged using "
            "the same half-open overlap rule. A bridge decomposes the change between "
            "the first and last derived period into additive deltas for the three "
            "start classes and a parallel-share change in percentage points. Each "
            "first-contract cohort also carries cumulative 30/60/90/180/365-day "
            "adoption milestones using the cohort as the denominator."
        ),
        formula=(
            "rate[t] = (count[t] - count[t-1]) / count[t-1]; "
            "compound = (last / first) ** (1 / (n - 1)) - 1; "
            "annualised = (1 + compound) ** periods_per_year - 1."
        ),
        edge_case=(
            "A zero previous count makes that period's rate undefined (null), never 100% "
            "or infinity. The compound rate is undefined with fewer than two periods or a "
            "zero first period. Derived start series include every calendar period from "
            "the first contract start through the as-of period, so quiet periods count "
            "as zero starts. Negative, boolean and float counts are rejected."
        ),
    ),
)

_BY_ID = {measure.id: measure for measure in GROWTH_MEASURES}


def get_measure(measure_id: str) -> GrowthMeasure | None:
    """Return the registered measure for ``measure_id`` or None for an unknown id."""
    return _BY_ID.get(measure_id)
