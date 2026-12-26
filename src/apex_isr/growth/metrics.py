"""Pure contract-timing and growth-rate calculations (Decimal, no clock)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, Decimal

Number = int | Decimal


class ContractViolation(ValueError):
    """Raised when a contract span or as-of date cannot be evaluated."""


@dataclass(frozen=True)
class ContractSpan:
    """A single customer contract on a half-open [started_at, ended_at) window."""

    customer_id: str
    contract_id: str
    started_at: datetime
    ended_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.customer_id or not self.contract_id:
            raise ContractViolation("customer_id and contract_id must be non-empty")
        _require_naive(self.started_at, "started_at")
        if self.ended_at is not None:
            _require_naive(self.ended_at, "ended_at")
            if self.ended_at < self.started_at:
                raise ContractViolation(
                    f"contract {self.contract_id!r} ends before it starts"
                )


@dataclass(frozen=True)
class ParallelCustomer:
    """Per-customer timing result for one contract portfolio."""

    customer_id: str
    contracts: int
    first_started_at: datetime
    parallel_at: datetime | None
    time_to_parallel_days: Decimal | None


@dataclass(frozen=True)
class ParallelMilestone:
    """Share of all customers reaching parallel contracts within N days."""

    days: int
    customers: int
    share: Decimal | None


@dataclass(frozen=True)
class ParallelBucket:
    """Customers falling into one elapsed-time bucket (or never reached)."""

    label: str
    customers: int
    share: Decimal | None


@dataclass(frozen=True)
class ParallelContractsReport:
    """Portfolio summary of time-to-parallel-contracts."""

    customers: int
    reached: int
    share_reached: Decimal | None
    median_days: Decimal | None
    p25_days: Decimal | None
    p75_days: Decimal | None
    entries: tuple[ParallelCustomer, ...]
    milestones: tuple[ParallelMilestone, ...]
    distribution: tuple[ParallelBucket, ...]


@dataclass(frozen=True)
class ParallelCohort:
    """One first-contract-start cohort of customers."""

    period_start: datetime
    customers: int
    contracts: int
    reached: int
    share_reached: Decimal
    median_days: Decimal | None
    milestones: tuple[ParallelMilestone, ...]


@dataclass(frozen=True)
class ParallelCohortReport:
    """Time-to-parallel aggregated by first-contract-start calendar period."""

    period: str
    cohorts: tuple[ParallelCohort, ...]


@dataclass(frozen=True)
class StartCompositionPoint:
    """Contract starts in one period classified by customer state."""

    period_start: datetime
    new_starts: int
    parallel_starts: int
    reengaged_starts: int
    total_starts: int
    parallel_share: Decimal | None


@dataclass(frozen=True)
class StartGrowthBridge:
    """Additive decomposition of the change between first and last periods."""

    first_period_start: datetime
    last_period_start: datetime
    first_total_starts: int
    last_total_starts: int
    delta_starts: int
    new_delta: int
    parallel_delta: int
    reengaged_delta: int
    parallel_share_change: Decimal | None


@dataclass(frozen=True)
class StartCompositionReport:
    """Contract-start composition over all periods and in total."""

    period: str
    points: tuple[StartCompositionPoint, ...]
    new_starts: int
    parallel_starts: int
    reengaged_starts: int
    total_starts: int
    parallel_share: Decimal | None
    bridge: StartGrowthBridge | None = None


@dataclass(frozen=True)
class GrowthReport:
    """Period rates plus compound and annualised summaries for a count series."""

    rates: tuple[Decimal | None, ...]
    latest_rate: Decimal | None
    compound_rate: Decimal | None
    annualised_rate: Decimal | None


@dataclass(frozen=True)
class ContractStartPoint:
    """Number of contracts that started in one calendar period."""

    period_start: datetime
    contracts_started: int


@dataclass(frozen=True)
class ContractStartSeries:
    """Contract-start counts and growth derived from the same contract spans."""

    period: str
    periods_per_year: int
    points: tuple[ContractStartPoint, ...]
    growth: GrowthReport


def _require_naive(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime):
        raise ContractViolation(f"{field_name} must be a datetime")
    if value.tzinfo is not None:
        raise ContractViolation(f"{field_name} must be timezone-naive UTC")


def _delta_days(delta: timedelta) -> Decimal:
    microseconds = (
        Decimal(delta.days) * Decimal(86_400_000_000)
        + Decimal(delta.seconds) * Decimal(1_000_000)
        + Decimal(delta.microseconds)
    )
    return microseconds / Decimal(86_400_000_000)


def _median(values: Sequence[Decimal]) -> Decimal | None:
    if not values:
        return None
    middle = len(values) // 2
    if len(values) % 2:
        return values[middle]
    return (values[middle - 1] + values[middle]) / Decimal(2)


def _nearest_rank(values: Sequence[Decimal], percentile: Decimal) -> Decimal | None:
    if not values:
        return None
    rank = (Decimal(len(values)) * percentile).to_integral_value(rounding=ROUND_CEILING)
    index = max(1, int(rank)) - 1
    return values[index]


def time_to_parallel_contracts(
    spans: Iterable[ContractSpan], *, as_of: datetime
) -> ParallelContractsReport:
    """Measure days from first contract to first overlap, per customer.

    ``as_of`` is naive UTC and closes open-ended spans. A customer reaches
    parallel contracts at the earliest later contract start that is strictly
    earlier than the latest active end seen so far.
    """
    _require_naive(as_of, "as_of")
    grouped: dict[str, list[ContractSpan]] = {}
    for span in spans:
        if not isinstance(span, ContractSpan):
            raise ContractViolation("spans must contain ContractSpan instances")
        if span.started_at > as_of:
            raise ContractViolation(
                f"contract {span.contract_id!r} starts after as_of"
            )
        grouped.setdefault(span.customer_id, []).append(span)

    entries: list[ParallelCustomer] = []
    reaching_days: list[Decimal] = []
    for customer_id in sorted(grouped):
        ordered = sorted(
            grouped[customer_id],
            key=lambda item: (item.started_at, item.contract_id),
        )
        first = ordered[0]
        first_start = first.started_at
        latest_end = first.ended_at if first.ended_at is not None else as_of
        parallel_at: datetime | None = None
        for span in ordered[1:]:
            if parallel_at is None and span.started_at < latest_end:
                parallel_at = span.started_at
            span_end = span.ended_at if span.ended_at is not None else as_of
            latest_end = max(latest_end, span_end)
        days = _delta_days(parallel_at - first_start) if parallel_at is not None else None
        if days is not None:
            reaching_days.append(days)
        entries.append(
            ParallelCustomer(
                customer_id=customer_id,
                contracts=len(ordered),
                first_started_at=first_start,
                parallel_at=parallel_at,
                time_to_parallel_days=days,
            )
        )

    customers = len(grouped)
    reached = len(reaching_days)
    ordered_days = sorted(reaching_days)
    milestones = tuple(
        ParallelMilestone(
            days=days,
            customers=sum(1 for value in reaching_days if value <= Decimal(days)),
            share=(
                Decimal(sum(1 for value in reaching_days if value <= Decimal(days)))
                / Decimal(customers)
                if customers
                else None
            ),
        )
        for days in _PARALLEL_MILESTONES
    )
    bins: tuple[tuple[str, Decimal | None, Decimal | None], ...] = (
        ("≤30 d", None, Decimal(30)),
        (">30–90 d", Decimal(30), Decimal(90)),
        (">90–180 d", Decimal(90), Decimal(180)),
        (">180–365 d", Decimal(180), Decimal(365)),
        (">365 d", Decimal(365), None),
    )
    distribution: list[ParallelBucket] = []
    for label, lower, upper in bins:
        count = sum(
            1
            for value in reaching_days
            if (lower is None or value > lower) and (upper is None or value <= upper)
        )
        distribution.append(
            ParallelBucket(
                label=label,
                customers=count,
                share=Decimal(count) / Decimal(customers) if customers else None,
            )
        )
    not_reached = customers - reached
    distribution.append(
        ParallelBucket(
            label="Not reached",
            customers=not_reached,
            share=Decimal(not_reached) / Decimal(customers) if customers else None,
        )
    )
    return ParallelContractsReport(
        customers=customers,
        reached=reached,
        share_reached=Decimal(reached) / Decimal(customers) if customers else None,
        median_days=_median(ordered_days),
        p25_days=_nearest_rank(ordered_days, Decimal("0.25")),
        p75_days=_nearest_rank(ordered_days, Decimal("0.75")),
        entries=tuple(entries),
        milestones=milestones,
        distribution=tuple(distribution),
    )


_PERIODS_PER_YEAR = {"month": 12, "quarter": 4, "year": 1}
_MAX_START_PERIODS = 480
_PARALLEL_MILESTONES = (30, 60, 90, 180, 365)


def _floor_period(value: datetime, period: str) -> datetime:
    if period == "month":
        return value.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if period == "quarter":
        month = ((value.month - 1) // 3) * 3 + 1
        return value.replace(
            month=month, day=1, hour=0, minute=0, second=0, microsecond=0
        )
    return value.replace(
        month=1, day=1, hour=0, minute=0, second=0, microsecond=0
    )


def _next_period(value: datetime, period: str) -> datetime:
    if period == "year":
        return value.replace(year=value.year + 1)
    months = 1 if period == "month" else 3
    index = value.month - 1 + months
    year = value.year + index // 12
    month = index % 12 + 1
    return datetime(year, month, 1)


def parallel_cohorts(
    spans: Iterable[ContractSpan], *, as_of: datetime, period: str = "quarter"
) -> ParallelCohortReport:
    """Group customers by first-contract-start period and timing outcome.

    Every customer belongs to the calendar period containing the first
    contract start. Cohorts without customers are omitted; unreached
    customers stay in the cohort denominator.
    """
    if period not in _PERIODS_PER_YEAR:
        raise ContractViolation("period must be 'month', 'quarter' or 'year'")
    report = time_to_parallel_contracts(spans, as_of=as_of)
    grouped: dict[datetime, list[ParallelCustomer]] = {}
    for entry in report.entries:
        key = _floor_period(entry.first_started_at, period)
        grouped.setdefault(key, []).append(entry)
    cohorts: list[ParallelCohort] = []
    for period_start in sorted(grouped):
        entries = grouped[period_start]
        reached_days = sorted(
            entry.time_to_parallel_days
            for entry in entries
            if entry.time_to_parallel_days is not None
        )
        customers = len(entries)
        reached = len(reached_days)
        cohort_milestones = tuple(
            ParallelMilestone(
                days=days,
                customers=sum(1 for value in reached_days if value <= Decimal(days)),
                share=(
                    Decimal(sum(1 for value in reached_days if value <= Decimal(days)))
                    / Decimal(customers)
                ),
            )
            for days in _PARALLEL_MILESTONES
        )
        cohorts.append(
            ParallelCohort(
                period_start=period_start,
                customers=customers,
                contracts=sum(entry.contracts for entry in entries),
                reached=reached,
                share_reached=Decimal(reached) / Decimal(customers),
                median_days=_median(reached_days),
                milestones=cohort_milestones,
            )
        )
    return ParallelCohortReport(period=period, cohorts=tuple(cohorts))


def contract_start_composition(
    spans: Iterable[ContractSpan], *, as_of: datetime, period: str = "quarter"
) -> StartCompositionReport:
    """Classify each contract start as new, parallel expansion or re-engaged.

    A customer's first contract is ``new``. A later contract starting strictly
    before the latest active end is ``parallel`` (the same half-open overlap
    rule as time-to-parallel). Any later contract starting at or after that
    end is ``reengaged``. Quiet periods stay in the series with zero starts
    and a null parallel share.
    """
    if period not in _PERIODS_PER_YEAR:
        raise ContractViolation("period must be 'month', 'quarter' or 'year'")
    contracts = list(spans)
    series = contract_start_growth(contracts, as_of=as_of, period=period)
    buckets: dict[datetime, list[int]] = {
        point.period_start: [0, 0, 0] for point in series.points
    }
    grouped: dict[str, list[ContractSpan]] = {}
    for span in contracts:
        grouped.setdefault(span.customer_id, []).append(span)
    for customer_id in sorted(grouped):
        ordered = sorted(
            grouped[customer_id], key=lambda item: (item.started_at, item.contract_id)
        )
        latest_end: datetime | None = None
        for index, span in enumerate(ordered):
            if index == 0:
                kind = 0
            elif latest_end is not None and span.started_at < latest_end:
                kind = 1
            else:
                kind = 2
            buckets[_floor_period(span.started_at, period)][kind] += 1
            span_end = span.ended_at if span.ended_at is not None else as_of
            latest_end = (
                span_end if latest_end is None else max(latest_end, span_end)
            )
    points: list[StartCompositionPoint] = []
    for point in series.points:
        new, parallel, reengaged = buckets[point.period_start]
        total = new + parallel + reengaged
        points.append(
            StartCompositionPoint(
                period_start=point.period_start,
                new_starts=new,
                parallel_starts=parallel,
                reengaged_starts=reengaged,
                total_starts=total,
                parallel_share=Decimal(parallel) / Decimal(total) if total else None,
            )
        )
    new_total = sum(point.new_starts for point in points)
    parallel_total = sum(point.parallel_starts for point in points)
    reengaged_total = sum(point.reengaged_starts for point in points)
    total_starts = sum(point.total_starts for point in points)
    bridge: StartGrowthBridge | None = None
    if len(points) >= 2:
        first = points[0]
        last = points[-1]
        bridge = StartGrowthBridge(
            first_period_start=first.period_start,
            last_period_start=last.period_start,
            first_total_starts=first.total_starts,
            last_total_starts=last.total_starts,
            delta_starts=last.total_starts - first.total_starts,
            new_delta=last.new_starts - first.new_starts,
            parallel_delta=last.parallel_starts - first.parallel_starts,
            reengaged_delta=last.reengaged_starts - first.reengaged_starts,
            parallel_share_change=(
                last.parallel_share - first.parallel_share
                if first.parallel_share is not None and last.parallel_share is not None
                else None
            ),
        )
    return StartCompositionReport(
        period=period,
        points=tuple(points),
        new_starts=new_total,
        parallel_starts=parallel_total,
        reengaged_starts=reengaged_total,
        total_starts=total_starts,
        parallel_share=(
            Decimal(parallel_total) / Decimal(total_starts) if total_starts else None
        ),
        bridge=bridge,
    )


def contract_start_growth(
    spans: Iterable[ContractSpan], *, as_of: datetime, period: str = "quarter"
) -> ContractStartSeries:
    """Derive contract-start counts and growth from contract spans.

    Every calendar period from the first contract start through the period
    containing ``as_of`` is included, so quiet periods count as zero starts.
    Periods are calendar months, quarters or years.
    """
    if period not in _PERIODS_PER_YEAR:
        raise ContractViolation("period must be 'month', 'quarter' or 'year'")
    _require_naive(as_of, "as_of")
    validated: list[ContractSpan] = []
    for span in spans:
        if not isinstance(span, ContractSpan):
            raise ContractViolation("spans must contain ContractSpan instances")
        if span.started_at > as_of:
            raise ContractViolation(
                f"contract {span.contract_id!r} starts after as_of"
            )
        validated.append(span)
    if not validated:
        return ContractStartSeries(
            period=period,
            periods_per_year=_PERIODS_PER_YEAR[period],
            points=(),
            growth=growth_report([], periods_per_year=_PERIODS_PER_YEAR[period]),
        )
    buckets: dict[datetime, int] = {}
    for span in validated:
        bucket = _floor_period(span.started_at, period)
        buckets[bucket] = buckets.get(bucket, 0) + 1
    current = _floor_period(
        min(span.started_at for span in validated), period
    )
    last = _floor_period(as_of, period)
    points: list[ContractStartPoint] = []
    while current <= last:
        if len(points) >= _MAX_START_PERIODS:
            raise ContractViolation(
                f"period range exceeds {_MAX_START_PERIODS} periods; narrow the spans or use a coarser period"
            )
        points.append(
            ContractStartPoint(
                period_start=current,
                contracts_started=buckets.get(current, 0),
            )
        )
        current = _next_period(current, period)
    counts = [point.contracts_started for point in points]
    return ContractStartSeries(
        period=period,
        periods_per_year=_PERIODS_PER_YEAR[period],
        points=tuple(points),
        growth=growth_report(counts, periods_per_year=_PERIODS_PER_YEAR[period]),
    )


def _validate_counts(counts: Sequence[Number]) -> list[Decimal]:
    if isinstance(counts, (str, bytes)):
        raise TypeError("counts must be a sequence of non-negative int or Decimal values")
    values: list[Decimal] = []
    for count in counts:
        if isinstance(count, bool) or not isinstance(count, (int, Decimal)):
            raise TypeError("counts must be int or Decimal, not bool/float/string")
        if isinstance(count, Decimal):
            if not count.is_finite():
                raise ValueError("counts must be finite")
            value = count
        else:
            value = Decimal(count)
        if value < 0:
            raise ValueError("counts must be non-negative")
        values.append(value)
    return values


def growth_rates(counts: Sequence[Number]) -> tuple[Decimal | None, ...]:
    """Period-over-period growth; a zero previous count yields None."""
    values = _validate_counts(counts)
    rates: list[Decimal | None] = []
    for index in range(1, len(values)):
        previous = values[index - 1]
        current = values[index]
        if previous == 0:
            rates.append(None)
        else:
            rates.append((current - previous) / previous)
    return tuple(rates)


def compound_growth_rate(counts: Sequence[Number]) -> Decimal | None:
    """CAGR over the series; None with fewer than two periods or a zero start."""
    values = _validate_counts(counts)
    if len(values) < 2 or values[0] == 0:
        return None
    periods = len(values) - 1
    return (values[-1] / values[0]) ** (Decimal(1) / Decimal(periods)) - Decimal(1)


def annualise(rate: Number, periods_per_year: Number) -> Decimal:
    """Annualise a per-period rate raised to ``periods_per_year`` periods."""
    if isinstance(rate, bool) or not isinstance(rate, (int, Decimal)):
        raise TypeError("rate must be int or Decimal")
    if isinstance(periods_per_year, bool) or not isinstance(periods_per_year, int):
        raise TypeError("periods_per_year must be an int")
    if periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive")
    base = Decimal(1) + Decimal(rate)
    if base < 0:
        raise ValueError("rate must be greater than or equal to -1")
    return (base**periods_per_year) - Decimal(1)


def growth_report(
    counts: Sequence[Number], *, periods_per_year: int | None = None
) -> GrowthReport:
    """Compute period rates, latest rate, compound rate and optional annualised rate."""
    if periods_per_year is not None:
        if isinstance(periods_per_year, bool) or not isinstance(periods_per_year, int):
            raise TypeError("periods_per_year must be an int")
        if periods_per_year <= 0:
            raise ValueError("periods_per_year must be positive")
    rates = growth_rates(counts)
    compound = compound_growth_rate(counts)
    annualised = (
        annualise(compound, periods_per_year)
        if compound is not None and periods_per_year is not None
        else None
    )
    return GrowthReport(
        rates=rates,
        latest_rate=rates[-1] if rates else None,
        compound_rate=compound,
        annualised_rate=annualised,
    )
