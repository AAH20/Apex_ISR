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
class ParallelContractsReport:
    """Portfolio summary of time-to-parallel-contracts."""

    customers: int
    reached: int
    share_reached: Decimal | None
    median_days: Decimal | None
    p25_days: Decimal | None
    p75_days: Decimal | None
    entries: tuple[ParallelCustomer, ...]


@dataclass(frozen=True)
class GrowthReport:
    """Period rates plus compound and annualised summaries for a count series."""

    rates: tuple[Decimal | None, ...]
    latest_rate: Decimal | None
    compound_rate: Decimal | None
    annualised_rate: Decimal | None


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
    return ParallelContractsReport(
        customers=customers,
        reached=reached,
        share_reached=Decimal(reached) / Decimal(customers) if customers else None,
        median_days=_median(ordered_days),
        p25_days=_nearest_rank(ordered_days, Decimal("0.25")),
        p75_days=_nearest_rank(ordered_days, Decimal("0.75")),
        entries=tuple(entries),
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
