export type ZoneId =
  | 'core_cbd'
  | 'tech_corridor'
  | 'dense_residential'
  | 'transit_ring'
  | 'suburban_edge'

export type TowerStatus = 'operational' | 'degraded' | 'congested' | 'outage'

export type ScenarioType =
  | 'congestion'
  | 'tower_outage'
  | 'traffic_spike'
  | 'backhaul_degradation'
  | 'signal_interference'
  | 'multi_tower_failure'

export type IncidentSeverity = 'low' | 'medium' | 'high' | 'critical'
export type IncidentPriority = 'P4' | 'P3' | 'P2' | 'P1'
export type IncidentStatus = 'active' | 'recovered' | 'resolved'
export type OptimizationStrategy = 'optimized' | 'greedy'
export type NavTab = 'overview' | 'incidents' | 'self-healing' | 'benchmarks'

export interface ApiErrorPayload {
  error_code: string
  message: string
  details?: Record<string, unknown>
}

export interface NeighborLink {
  neighbor_id: string
  distance_km: number
  handover_permitted: boolean
}

export interface TowerTelemetry {
  tower_id: string
  name: string
  zone: ZoneId
  lat: number
  lon: number
  x: number
  y: number
  tick: number
  sim_timestamp: string
  status: TowerStatus
  max_capacity_users: number
  radio_capacity_mbps: number
  backhaul_capacity_mbps: number
  native_offered_demand_users: number
  incoming_redistributed_users: number
  outgoing_redistributed_users: number
  offered_demand_users: number
  served_users: number
  unserved_users: number
  connected_users: number
  utilization: number
  offered_load_ratio: number
  latency_ms: number | null
  packet_loss_pct: number | null
  signal_strength_dbm: number | null
  throughput_mbps: number | null
  backhaul_utilization: number | null
  tower_availability: number
  is_anomaly: boolean
  anomaly_score: number | null
  detection_method: string | null
  neighbors: NeighborLink[]
}

export interface TopologyEdge {
  source: string
  target: string
  distance_km: number
}

export interface ActiveAllocation {
  allocation_id: string
  source_tower_id: string
  target_tower_id: string
  users: number
  created_at_tick: number
  note: string
}

export interface NetworkSummary {
  run_id: string
  seed: number
  tick: number
  state_version: number
  sim_timestamp: string
  total_towers: number
  healthy_towers: number
  degraded_towers: number
  congested_towers: number
  offline_towers: number
  total_capacity_users: number
  total_native_demand: number
  total_served_customers: number
  total_unserved_customers: number
  total_redistributed_users: number
  estimated_degraded_customers: number
  estimated_affected_customers: number
  tower_availability_pct: number
  customer_service_availability_pct: number
  avg_latency_ms: number | null
  p95_latency_ms: number | null
  avg_packet_loss_pct: number | null
  network_health_score: number
  health_score_components: Record<string, number>
  active_incidents_by_severity: Record<string, number>
  active_incident_count: number
  recovered_incident_count: number
  resolved_incident_count: number
  synthetic_estimate_note: string
}

export interface TopologyResponse {
  run_id: string
  seed: number
  tick: number
  state_version: number
  towers: TowerTelemetry[]
  edges: TopologyEdge[]
  active_allocations: ActiveAllocation[]
}

export interface EvidenceItem {
  metric: string
  observed_value: number | string | null
  threshold: number | string | null
  direction: 'above' | 'below' | 'missing' | 'info'
  contribution: number
  message: string
}

export interface NeighborContext {
  total_neighbors: number
  operational_neighbors: number
  offline_neighbors: number
  high_latency_neighbors: number
  congested_neighbors: number
  avg_neighbor_latency_ms: number | null
  avg_neighbor_utilization: number | null
  summary: string
}

export interface RootCauseDiagnosis {
  tower_id: string
  primary_cause: string
  alternative_causes: Array<[string, number]>
  evidence_strength: number
  evidence: EvidenceItem[]
  neighbor_context: NeighborContext
  recommended_actions: string[]
  confirmation_status: 'probable_unconfirmed'
  caveat: string
}

export interface SeverityFactor {
  name: string
  points: number
  max_points: number
  detail: string
}

export interface SeverityAssessment {
  severity: IncidentSeverity
  priority: IncidentPriority
  score: number
  factors: SeverityFactor[]
  explanation: string
}

export interface IncidentRecord {
  incident_id: string
  dedup_key: string
  run_id: string
  tower_ids: string[]
  status: IncidentStatus
  detection_method: string
  ml_detected: boolean
  threshold_detected: boolean
  ml_anomaly_score: number | null
  probable_cause: string
  confirmation_status: 'probable_unconfirmed'
  evidence_strength: number
  evidence: EvidenceItem[]
  diagnosis: RootCauseDiagnosis
  severity: IncidentSeverity
  priority: IncidentPriority
  severity_score: number
  severity_assessment: SeverityAssessment
  affected_customers: number
  disconnected_customers: number
  degraded_customers: number
  peak_affected_customers: number
  peak_disconnected_customers: number
  peak_severity: IncidentSeverity
  first_seen_tick: number
  last_seen_tick: number
  recovered_at_tick: number | null
  resolved_at_tick: number | null
  occurrence_count: number
  consecutive_normal_ticks: number
  cause_history: string[]
  updated_at?: string
}

export interface IncidentsResponse {
  run_id: string | null
  all_runs: boolean
  status_filter: string
  severity_filter: string | null
  limit: number
  offset: number
  count: number
  items: IncidentRecord[]
}

export interface TowerDetailResponse {
  run_id: string
  state_version: number
  tower: TowerTelemetry
  neighbor_statuses: Array<{
    tower_id: string
    distance_km: number
    status: TowerStatus
    utilization: number
    latency_ms: number | null
    served_users: number
    max_capacity_users: number
  }>
  probable_diagnosis: RootCauseDiagnosis | null
  customer_impact: {
    tower_id: string
    offered_demand_users: number
    served_users: number
    disconnected_customers: number
    degraded_customers: number
    affected_customers: number
    service_degradation_pct: number
    data_completeness: string
  }
  recent_history: Array<{
    tick: number
    sim_timestamp: string
    utilization: number
    offered_demand_users: number
    served_users: number
    unserved_users: number
    latency_ms: number | null
    packet_loss_pct: number | null
    signal_strength_dbm: number | null
    throughput_mbps: number | null
  }>
}

export interface NetworkHistoryPoint {
  run_id?: string
  tick: number
  sim_timestamp: string
  total_native_demand: number
  total_served_users: number
  total_unserved_users: number
  avg_utilization: number
  avg_latency_ms: number | null
  avg_packet_loss_pct: number | null
  outage_towers: number
  anomalies: number
}

export interface TelemetryHistoryResponse {
  run_id: string
  tower_id: string | null
  limit: number
  offset: number
  count: number
  items: NetworkHistoryPoint[]
}

export interface ActiveScenario {
  scenario_id: string
  scenario_type: ScenarioType
  target_tower_ids: string[]
  severity: number
  start_tick: number
  duration_ticks: number
  end_tick: number
}

export interface ScenarioCatalogItem {
  scenario_type: ScenarioType
  description: string
  default_targets: string[]
  default_severity: number
  default_duration_ticks: number
}

export interface SimulationStatus {
  run_id: string
  seed: number
  tick: number
  state_version: number
  sim_timestamp: string
  is_running: boolean
  tick_interval_ms: number
  ml_status: string
  ml_model_loaded: boolean
  active_scenarios: ActiveScenario[]
  active_allocation_count: number
  connected_ws_clients: number
  restart_policy: string
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  app_name: string
  version: string
  environment: string
  simulation_mode: 'synthetic'
  default_seed: number
  run_id: string | null
  tick: number | null
  state_version: number | null
  simulation_running: boolean
  database_connected: boolean
  ml_model_loaded: boolean
  ml_status: string
  ml_regenerate_command: string | null
  uptime_seconds: number
  timestamp: string
}

export interface TransferEdge {
  source_tower_id: string
  target_tower_id: string
  users: number
  purpose: 'unserved_restoration' | 'proactive_load_balance'
  distance_km: number
  estimated_cost: number
  projected_receiver_util: number
}

export interface TowerRecoveryDelta {
  tower_id: string
  status_before: string
  status_after: string
  offered_before: number
  offered_after: number
  served_before: number
  served_after: number
  unserved_before: number
  unserved_after: number
  utilization_before: number
  utilization_after: number
  latency_before_ms: number | null
  latency_after_ms: number | null
  packet_loss_before_pct: number | null
  packet_loss_after_pct: number | null
}

export interface NetworkRecoveryMetrics {
  total_native_demand: number
  total_served_customers: number
  total_unserved_customers: number
  estimated_degraded_customers: number
  estimated_affected_customers: number
  tower_availability_pct: number
  customer_service_availability_pct: number
  mean_latency_ms: number | null
  demand_weighted_latency_ms: number | null
  mean_packet_loss_pct: number | null
  peak_receiver_utilization: number
  utilization_std_dev: number
  network_health_score: number
}

export interface RecoveryPlan {
  plan_id: string
  run_id: string
  state_version: number
  tick: number
  strategy: OptimizationStrategy
  solver_status: string
  is_optimal: boolean
  solver_message: string
  solver_runtime_ms: number
  transfers: TransferEdge[]
  tower_deltas: TowerRecoveryDelta[]
  total_unserved_demand_before: number
  total_restored_unserved_users: number
  total_proactive_moved_users: number
  total_reallocated_users: number
  remaining_unserved_users: number
  infeasible_sources: string[]
  total_transfer_cost: number
  before_metrics: NetworkRecoveryMetrics
  after_metrics: NetworkRecoveryMetrics
  constraint_check: {
    all_passed: boolean
    recovery_induced_violations: number
    pre_existing_over_safe_towers: string[]
    errors: string[]
  }
  allocation_policy: string
  explanation: string[]
}

export interface RecoveryPreviewResponse {
  run_id: string
  state_version: number
  tick: number
  is_simulation_paused: boolean
  workflow_note: string
  optimized: RecoveryPlan
  greedy: RecoveryPlan
  comparison: {
    served_delta_opt_minus_greedy: number
    unserved_delta_opt_minus_greedy: number
    health_delta_opt_minus_greedy: number
    latency_delta_opt_minus_greedy_ms: number | null
    util_std_delta_opt_minus_greedy: number
    cost_delta_opt_minus_greedy: number
    outcome_summary: string
  }
}

export interface RecoveryApplyResponse {
  idempotent_replay: boolean
  receipt: {
    plan_id: string
    idempotency_key: string
    strategy: OptimizationStrategy
    based_on_run_id: string
    based_on_state_version: number
    applied_state_version: number
    tick: number
    reallocated_users: number
    restored_unserved_users: number
    remaining_unserved_users: number
  }
  event: RecoveryEventRecord
  summary: NetworkSummary
}

export interface RecoveryEventRecord {
  id: number
  plan_id: string
  idempotency_key: string
  run_id: string
  based_on_state_version: number
  applied_state_version: number
  tick: number
  strategy: OptimizationStrategy
  solver_status: string
  reallocated_users: number
  restored_unserved_users: number
  remaining_unserved_users: number
  total_transfer_cost: number
  transfers: TransferEdge[]
  infeasible_sources: string[]
  before_metrics: NetworkRecoveryMetrics
  after_metrics: NetworkRecoveryMetrics
  created_at: string
}

export interface RecoveryHistoryResponse {
  run_id: string | null
  all_runs: boolean
  limit: number
  offset: number
  count: number
  items: RecoveryEventRecord[]
}

export interface BinaryMetrics {
  total_samples: number
  positive_samples: number
  negative_samples: number
  accuracy: number
  precision: number
  recall: number
  f1_score: number
  false_positive_rate: number
  specificity: number
  confusion_matrix: [[number, number], [number, number]]
  tn: number
  fp: number
  fn: number
  tp: number
  roc_auc: number | null
  pr_auc: number | null
  inference_time_ms?: number
  inference_ms_per_1k_rows?: number
}

export interface MlEvaluationResponse {
  ml_status: string
  ml_model_loaded: boolean
  regenerate_command: string
  report: {
    generated_at_utc: string
    disclaimer: string
    splits: Record<string, {
      seeds: number[]
      total_samples: number
      active_samples: number
      outage_samples?: number
      positive_samples: number
      negative_samples: number
    }>
    feature_schema: {
      selected_features: string[]
      normalize_throughput: boolean
      validation_ablation: Record<string, unknown>
    }
    model: {
      algorithm: string
      params: Record<string, unknown>
      score_direction: string
      calibration: {
        threshold: number
        validation_f1: number
        validation_precision: number
        validation_recall: number
        validation_fpr: number
        max_fpr_constraint: number
        constraint_satisfied: boolean
      }
      dataset_generation_ms: number
      training_time_ms: number
    }
    test_evaluation: {
      end_to_end: {
        isolation_forest_hybrid: BinaryMetrics
        threshold_baseline: BinaryMetrics
      }
      active_towers_only: {
        isolation_forest: BinaryMetrics
        threshold_baseline: BinaryMetrics
      }
      per_scenario_recall: {
        isolation_forest_hybrid: Record<string, { samples: number; detected: number; recall: number | null }>
        threshold_baseline: Record<string, { samples: number; detected: number; recall: number | null }>
      }
      false_positive_analysis: {
        isolation_forest: {
          active_fpr: number
          active_false_positives: number
          active_normal_samples: number
          high_demand_fpr: number
          high_demand_false_positives: number
          high_demand_normal_samples: number
        }
        threshold_baseline: {
          active_fpr: number
          active_false_positives: number
          active_normal_samples: number
          high_demand_fpr: number
          high_demand_false_positives: number
          high_demand_normal_samples: number
        }
      }
    }
  }
}

export interface BenchmarkReportResponse {
  generated_at_utc: string
  solver: string
  allocation_policy: string
  summary: {
    total_evaluations: number
    seeds: number[]
    optimized_beats_greedy_on_served: number
    greedy_beats_optimized_on_served: number
    ties_on_served: number
    ties_optimized_lower_cost: number
    ties_greedy_lower_cost: number
    exact_ties: number
    non_optimal_solver_runs: number
    total_recovery_violations: number
    optimized_avg_runtime_ms: number
    optimized_max_runtime_ms: number
    greedy_avg_runtime_ms: number
  }
  toy_shared_capacity_example: {
    exhaustive_optimal_restored: number
    optimized_restored: number
    greedy_restored: number
    optimized_unserved: number
    greedy_unserved: number
  }
  results: Array<{
    scenario_key: string
    scenario_name: string
    seed: number
    before_unserved: number
    before_health: number
    optimized: {
      status: string
      is_optimal: boolean
      runtime_ms: number
      after_served: number
      after_unserved: number
      after_health: number
      total_cost: number
      violations: number
      infeasible_sources: string[]
    }
    greedy: {
      status: string
      runtime_ms: number
      after_served: number
      after_unserved: number
      after_health: number
      total_cost: number
      violations: number
      infeasible_sources: string[]
    }
    served_delta_opt_minus_greedy: number
    cost_delta_opt_minus_greedy: number
    outcome_summary: string
  }>
}

export interface WsTelemetryMessage {
  type: 'snapshot' | 'telemetry_update' | 'simulation_status'
  schema_version: string
  run_id?: string
  state_version?: number
  tick?: number
  timestamp: string
  simulation_status: SimulationStatus
  summary?: NetworkSummary
  towers?: TowerTelemetry[]
  incidents?: IncidentRecord[]
  active_allocations?: ActiveAllocation[]
}
