"""Buyer-fit and contract-growth primitives for Apex ISR.

The registries in this package are the single source of truth for the
"Who it's for" console view and /v1/buyers + /v1/growth/analyze.
"""

from .icp import ICPS, ICPProfile, get_icp
from .measures import GROWTH_MEASURES, GrowthMeasure, get_measure
from .metrics import (
    ContractSpan,
    ContractViolation,
    GrowthReport,
    ParallelContractsReport,
    ParallelCustomer,
    annualise,
    compound_growth_rate,
    growth_rates,
    growth_report,
    time_to_parallel_contracts,
)

__all__ = [
    "GROWTH_MEASURES",
    "ICPS",
    "ContractSpan",
    "ContractViolation",
    "GrowthMeasure",
    "GrowthReport",
    "ICPProfile",
    "ParallelContractsReport",
    "ParallelCustomer",
    "annualise",
    "compound_growth_rate",
    "get_icp",
    "get_measure",
    "growth_rates",
    "growth_report",
    "time_to_parallel_contracts",
]
