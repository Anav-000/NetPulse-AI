"""Strongly typed models for capacity-constrained self-healing optimization.

All latency, packet loss, throughput, degradation, and network health metrics
are synthetic model estimates computed from the digital twin's own equations.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

OptimizationStrategy = Literal["optimized", "greedy"]
TransferPurpose = Literal["unserved_restoration", "proactive_load_balance"]
SolverStatusLabel = Literal[
    "optimal",
    "feasible_non_optimal",
    "no_recovery_needed",
    "no_feasible_transfers",
    "timeout",
    "solver_error",
]

SAFE_CAPACITY_RATIO = 0.85
BAND_1_UPPER_RATIO = 0.65
BAND_2_UPPER_RATIO = 0.78
TARGET_UTIL_RATIO = 0.80


@dataclass(frozen=True)
class TowerRecoveryDemand:
    """Eligible single-hop offload demand derived from a tower's native demand."""

    tower_id: str
    is_outage: bool
    is_degraded: bool
    native_demand_users: int
    max_capacity_users: int
    unserved_eligible_users: int   # outage demand or overflow > max_capacity
    proactive_eligible_users: int  # congestion/degraded offload demand

    @property
    def total_eligible_users(self) -> int:
        return self.unserved_eligible_users + self.proactive_eligible_users


@dataclass(frozen=True)
class ReceiverCapacity:
    """Eligible operational receiver headroom split into 3 cost bands (<= 85%)."""

    tower_id: str
    native_demand_users: int
    max_capacity_users: int
    safe_capacity_users: int       # floor(0.85 * max_capacity_users)
    band1_cap: int                 # up to 65%
    band2_cap: int                 # 65% -> 78%
    band3_cap: int                 # 78% -> 85%
    health_penalty: float          # distance-independent receiver quality penalty

    @property
    def total_headroom(self) -> int:
        return self.band1_cap + self.band2_cap + self.band3_cap


@dataclass(frozen=True)
class PermittedEdge:
    """Directed single-hop candidate transfer edge from source -> operational receiver."""

    source_tower_id: str
    target_tower_id: str
    distance_km: float


@dataclass(frozen=True)
class RecoveryProblem:
    """Immutable constraint formulation shared identically by MILP and greedy."""

    run_id: str
    state_version: int
    tick: int
    sources: tuple[TowerRecoveryDemand, ...]
    receivers: tuple[ReceiverCapacity, ...]
    edges: tuple[PermittedEdge, ...]
    pre_existing_over_safe_towers: tuple[str, ...]
    safe_capacity_ratio: float = SAFE_CAPACITY_RATIO
    target_util_ratio: float = TARGET_UTIL_RATIO

    @property
    def total_unserved_eligible(self) -> int:
        return sum(s.unserved_eligible_users for s in self.sources)

    @property
    def total_proactive_eligible(self) -> int:
        return sum(s.proactive_eligible_users for s in self.sources)

    @property
    def total_receiver_headroom(self) -> int:
        return sum(r.total_headroom for r in self.receivers)


@dataclass(frozen=True)
class TransferEdge:
    """Integer customer transfer from one source tower to an adjacent receiver."""

    source_tower_id: str
    target_tower_id: str
    users: int
    purpose: TransferPurpose
    distance_km: float
    estimated_cost: float
    projected_receiver_util: float


@dataclass(frozen=True)
class TowerRecoveryDelta:
    """Before-vs-after impact for a tower touched by the recovery plan."""

    tower_id: str
    status_before: str
    status_after: str
    offered_before: int
    offered_after: int
    served_before: int
    served_after: int
    unserved_before: int
    unserved_after: int
    utilization_before: float
    utilization_after: float
    latency_before_ms: float | None
    latency_after_ms: float | None
    packet_loss_before_pct: float | None
    packet_loss_after_pct: float | None


@dataclass(frozen=True)
class NetworkRecoveryMetrics:
    """Network-wide synthetic KPIs computed via the digital twin's own equations."""

    total_native_demand: int
    total_served_customers: int
    total_unserved_customers: int
    estimated_degraded_customers: int
    estimated_affected_customers: int
    tower_availability_pct: float
    customer_service_availability_pct: float
    mean_latency_ms: float | None
    demand_weighted_latency_ms: float | None
    mean_packet_loss_pct: float | None
    peak_receiver_utilization: float
    utilization_std_dev: float
    network_health_score: float


@dataclass(frozen=True)
class ConstraintCheckResult:
    """Post-solve verification of every hard optimization invariant."""

    all_passed: bool
    integer_non_negative: bool
    operational_receivers_only: bool
    permitted_adjacency_only: bool
    no_self_loops_or_cycles: bool
    outgoing_within_native_demand: bool
    safe_capacity_respected: bool
    physical_capacity_respected: bool
    customer_conservation_exact: bool
    recovery_induced_violations: int
    pre_existing_over_safe_towers: tuple[str, ...]
    errors: tuple[str, ...]


@dataclass(frozen=True)
class RecoveryPlan:
    """Complete state-versioned simulated recovery plan (non-mutating preview DTO)."""

    plan_id: str
    run_id: str
    state_version: int
    tick: int
    strategy: OptimizationStrategy
    solver_status: SolverStatusLabel
    is_optimal: bool
    solver_message: str
    solver_runtime_ms: float
    transfers: tuple[TransferEdge, ...]
    tower_deltas: tuple[TowerRecoveryDelta, ...]
    total_unserved_demand_before: int
    total_restored_unserved_users: int
    total_proactive_moved_users: int
    total_reallocated_users: int
    remaining_unserved_users: int
    infeasible_sources: tuple[str, ...]
    total_transfer_cost: float
    before_metrics: NetworkRecoveryMetrics
    after_metrics: NetworkRecoveryMetrics
    constraint_check: ConstraintCheckResult
    allocation_policy: str
    explanation: tuple[str, ...]


@dataclass(frozen=True)
class StrategyBenchmarkResult:
    """Honest side-by-side comparison of Optimized vs Greedy on identical state."""

    scenario_name: str
    seed: int
    run_id: str
    state_version: int
    optimized: RecoveryPlan
    greedy: RecoveryPlan
    served_delta_opt_minus_greedy: int
    unserved_delta_opt_minus_greedy: int
    health_delta_opt_minus_greedy: float
    latency_delta_opt_minus_greedy_ms: float | None
    util_std_delta_opt_minus_greedy: float
    cost_delta_opt_minus_greedy: float
    outcome_summary: str
