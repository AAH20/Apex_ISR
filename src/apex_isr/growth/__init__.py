"""Buyer-fit and contract-growth primitives for Apex ISR.

The registries in this package are the single source of truth for the
"Who it's for" console view and /v1/buyers + /v1/growth/analyze.
"""

from .brief import (
    PROCUREMENT_CHECKS,
    BuyerBrief,
    ProcurementCheck,
    build_buyer_brief,
)
from .evidence import (
    EVIDENCE_ITEMS,
    EvidenceItem,
    EvidenceItemPayload,
    EvidencePack,
    build_evidence_pack,
)
from .icp import (
    BUYER_SIGNALS,
    ICPS,
    BuyerSignal,
    ICPMatch,
    ICPProfile,
    get_icp,
    match_profiles,
)
from .measures import GROWTH_MEASURES, GrowthMeasure, get_measure
from .metrics import (
    ContractSpan,
    ContractStartPoint,
    ContractStartSeries,
    ContractViolation,
    GrowthReport,
    ParallelBucket,
    ParallelCohort,
    ParallelCohortReport,
    ParallelContractsReport,
    ParallelCustomer,
    ParallelMilestone,
    annualise,
    compound_growth_rate,
    contract_start_growth,
    growth_rates,
    growth_report,
    parallel_cohorts,
    time_to_parallel_contracts,
)
from .runbook import (
    EvaluationRunbook,
    RunbookStep,
    RunbookStepPayload,
    build_evaluation_runbook,
)
from .trust import TRUST_FACTS, TRUST_FLOW, TrustFact, TrustFlowStep

__all__ = [
    "BUYER_SIGNALS",
    "EVIDENCE_ITEMS",
    "GROWTH_MEASURES",
    "ICPS",
    "PROCUREMENT_CHECKS",
    "TRUST_FACTS",
    "TRUST_FLOW",
    "BuyerBrief",
    "BuyerSignal",
    "ContractSpan",
    "ContractStartPoint",
    "ContractStartSeries",
    "ContractViolation",
    "EvaluationRunbook",
    "EvidenceItem",
    "EvidenceItemPayload",
    "EvidencePack",
    "GrowthMeasure",
    "GrowthReport",
    "ICPMatch",
    "ICPProfile",
    "ParallelBucket",
    "ParallelCohort",
    "ParallelCohortReport",
    "ParallelContractsReport",
    "ParallelCustomer",
    "ParallelMilestone",
    "ProcurementCheck",
    "RunbookStep",
    "RunbookStepPayload",
    "TrustFact",
    "TrustFlowStep",
    "annualise",
    "build_buyer_brief",
    "build_evaluation_runbook",
    "build_evidence_pack",
    "compound_growth_rate",
    "contract_start_growth",
    "get_icp",
    "get_measure",
    "growth_rates",
    "growth_report",
    "match_profiles",
    "parallel_cohorts",
    "time_to_parallel_contracts",
]
