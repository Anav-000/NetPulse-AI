import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useNocStore } from '../store/nocStore'
import { IncidentsPage } from './IncidentsPage'
import { SelfHealingPage } from './SelfHealingPage'
import { BenchmarksPage } from './BenchmarksPage'
import type { IncidentRecord, RecoveryPreviewResponse } from '../types/api'

function renderWithClient(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>)
}

function makePlanBundle(runId: string, stateVersion: number): RecoveryPreviewResponse {
  const baseMetrics = {
    total_native_demand: 1000,
    total_served_customers: 800,
    total_unserved_customers: 200,
    estimated_degraded_customers: 0,
    estimated_affected_customers: 200,
    tower_availability_pct: 93.3,
    customer_service_availability_pct: 80.0,
    mean_latency_ms: 25,
    demand_weighted_latency_ms: 26,
    mean_packet_loss_pct: 0.1,
    peak_receiver_utilization: 0.65,
    utilization_std_dev: 0.1,
    network_health_score: 94.0,
  }
  const afterMetrics = {
    ...baseMetrics,
    total_served_customers: 1000,
    total_unserved_customers: 0,
    estimated_affected_customers: 0,
    customer_service_availability_pct: 100.0,
    peak_receiver_utilization: 0.78,
    network_health_score: 98.5,
  }
  return {
    run_id: runId,
    state_version: stateVersion,
    tick: 10,
    is_simulation_paused: true,
    workflow_note: 'paused',
    comparison: {
      served_delta_opt_minus_greedy: 0,
      unserved_delta_opt_minus_greedy: 0,
      health_delta_opt_minus_greedy: 0.1,
      latency_delta_opt_minus_greedy_ms: -1,
      util_std_delta_opt_minus_greedy: -0.02,
      cost_delta_opt_minus_greedy: -120,
      outcome_summary: 'Tie on served; optimized lower cost',
    },
    optimized: {
      plan_id: `PLN-OPT-${stateVersion}-aaa`,
      run_id: runId,
      state_version: stateVersion,
      tick: 10,
      strategy: 'optimized',
      solver_status: 'optimal',
      is_optimal: true,
      solver_message: 'ok',
      solver_runtime_ms: 14.5,
      transfers: [
        {
          source_tower_id: 'TWR-001',
          target_tower_id: 'TWR-002',
          users: 200,
          purpose: 'unserved_restoration',
          distance_km: 1.4,
          estimated_cost: 300,
          projected_receiver_util: 0.78,
        },
      ],
      tower_deltas: [],
      total_unserved_demand_before: 200,
      total_restored_unserved_users: 200,
      total_proactive_moved_users: 0,
      total_reallocated_users: 200,
      remaining_unserved_users: 0,
      infeasible_sources: [],
      total_transfer_cost: 300,
      before_metrics: baseMetrics,
      after_metrics: afterMetrics,
      constraint_check: {
        all_passed: true,
        recovery_induced_violations: 0,
        pre_existing_over_safe_towers: [],
        errors: [],
      },
      allocation_policy: 'atomic',
      explanation: [],
    },
    greedy: {
      plan_id: `PLN-GRD-${stateVersion}-bbb`,
      run_id: runId,
      state_version: stateVersion,
      tick: 10,
      strategy: 'greedy',
      solver_status: 'feasible_non_optimal',
      is_optimal: false,
      solver_message: 'ok',
      solver_runtime_ms: 0.4,
      transfers: [
        {
          source_tower_id: 'TWR-001',
          target_tower_id: 'TWR-003',
          users: 200,
          purpose: 'unserved_restoration',
          distance_km: 2.1,
          estimated_cost: 420,
          projected_receiver_util: 0.84,
        },
      ],
      tower_deltas: [],
      total_unserved_demand_before: 200,
      total_restored_unserved_users: 200,
      total_proactive_moved_users: 0,
      total_reallocated_users: 200,
      remaining_unserved_users: 0,
      infeasible_sources: [],
      total_transfer_cost: 420,
      before_metrics: baseMetrics,
      after_metrics: { ...afterMetrics, peak_receiver_utilization: 0.84 },
      constraint_check: {
        all_passed: true,
        recovery_induced_violations: 0,
        pre_existing_over_safe_towers: [],
        errors: [],
      },
      allocation_policy: 'atomic',
      explanation: [],
    },
  }
}

const SAMPLE_INCIDENTS: IncidentRecord[] = [
  {
    incident_id: 'INC-1001',
    dedup_key: 'run-1:TWR-001',
    run_id: 'run-1',
    tower_ids: ['TWR-001'],
    status: 'resolved',
    detection_method: 'heartbeat',
    ml_detected: false,
    threshold_detected: true,
    ml_anomaly_score: null,
    probable_cause: 'tower_outage',
    confirmation_status: 'probable_unconfirmed',
    evidence_strength: 0.95,
    evidence: [
      {
        metric: 'tower_availability',
        observed_value: 0,
        threshold: 1,
        direction: 'below',
        contribution: 0.95,
        message: 'Tower heartbeat lost.',
      },
    ],
    diagnosis: {
      tower_id: 'TWR-001',
      primary_cause: 'tower_outage',
      alternative_causes: [],
      evidence_strength: 0.95,
      evidence: [],
      neighbor_context: {
        total_neighbors: 4,
        operational_neighbors: 4,
        offline_neighbors: 0,
        high_latency_neighbors: 0,
        congested_neighbors: 0,
        avg_neighbor_latency_ms: 21,
        avg_neighbor_utilization: 0.6,
        summary: '4/4 operational neighbors healthy.',
      },
      recommended_actions: ['Dispatch power check'],
      confirmation_status: 'probable_unconfirmed',
      caveat: 'Synthetic heuristic rule match.',
    },
    severity: 'critical',
    priority: 'P1',
    severity_score: 78.5,
    severity_assessment: {
      severity: 'critical',
      priority: 'P1',
      score: 78.5,
      factors: [{ name: 'Unserved Demand', points: 35, max_points: 40, detail: 'High unserved' }],
      explanation: 'Outage impacting customers.',
    },
    affected_customers: 0,
    disconnected_customers: 0,
    degraded_customers: 0,
    peak_affected_customers: 750,
    peak_disconnected_customers: 750,
    peak_severity: 'critical',
    first_seen_tick: 3,
    last_seen_tick: 8,
    recovered_at_tick: 11,
    resolved_at_tick: 15,
    occurrence_count: 6,
    consecutive_normal_ticks: 4,
    cause_history: ['tower_outage'],
  },
]

describe('Phase 9D redesigned page regressions', () => {
  beforeEach(() => {
    useNocStore.getState().resetLiveState()
    vi.restoreAllMocks()
  })

  it('suppresses stale badge when matching plan is verified applied, keeping Apply disabled', async () => {
    const user = userEvent.setup()
    const bundle = makePlanBundle('run-1', 50)
    useNocStore.setState({
      runId: 'run-1',
      stateVersion: 50,
      previewBundle: bundle,
      previewStrategy: 'optimized',
      simulationStatus: {
        run_id: 'run-1',
        seed: 42,
        tick: 10,
        state_version: 50,
        sim_timestamp: '2026-01-01T00:00:00Z',
        is_running: false,
        tick_interval_ms: 1500,
        ml_status: 'ready',
        ml_model_loaded: true,
        active_scenarios: [],
        active_allocation_count: 0,
        connected_ws_clients: 1,
        restart_policy: 'fresh',
      },
    })

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string) => {
        if (input.includes('/api/recovery/apply')) {
          // Simulate state version advancing from 50 -> 51 on apply!
          useNocStore.setState({ stateVersion: 51 })
          return new Response(
            JSON.stringify({
              idempotent_replay: false,
              receipt: {
                plan_id: bundle.optimized.plan_id,
                idempotency_key: 'k-1',
                strategy: 'optimized',
                based_on_run_id: 'run-1',
                based_on_state_version: 50,
                applied_state_version: 51,
                tick: 10,
                reallocated_users: 200,
                restored_unserved_users: 200,
                remaining_unserved_users: 0,
              },
              event: {
                id: 1,
                plan_id: bundle.optimized.plan_id,
                idempotency_key: 'k-1',
                run_id: 'run-1',
                based_on_state_version: 50,
                applied_state_version: 51,
                tick: 10,
                strategy: 'optimized',
                solver_status: 'optimal',
                reallocated_users: 200,
                restored_unserved_users: 200,
                remaining_unserved_users: 0,
                total_transfer_cost: 300,
                transfers: [],
                infeasible_sources: [],
                before_metrics: bundle.optimized.before_metrics,
                after_metrics: bundle.optimized.after_metrics,
                created_at: '2026-01-01T00:00:00Z',
              },
              summary: {
                run_id: 'run-1',
                state_version: 51,
              },
            }),
            { status: 200 },
          )
        }
        return new Response(
          JSON.stringify({ run_id: 'run-1', all_runs: true, limit: 50, offset: 0, count: 0, items: [] }),
          { status: 200 },
        )
      }),
    )

    renderWithClient(<SelfHealingPage />)
    const applyBtn = screen.getByRole('button', { name: /Apply Optimized/i })
    expect(applyBtn).not.toBeDisabled()

    await user.click(applyBtn)
    expect(await screen.findByText(/Applied — live state updated/i)).toBeInTheDocument()
    expect(screen.queryByText(/Stale preview — regenerate before applying/i)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /3\. Applied/i })).toBeDisabled()
  })

  it('renders honest recorded lifecycle milestones in IncidentsPage detail drawer', async () => {
    const user = userEvent.setup()
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        new Response(
          JSON.stringify({
            run_id: 'run-1',
            all_runs: false,
            status_filter: 'all',
            severity_filter: null,
            limit: 100,
            offset: 0,
            count: 1,
            items: SAMPLE_INCIDENTS,
          }),
          { status: 200 },
        ),
      ),
    )

    renderWithClient(<IncidentsPage />)
    const row = await screen.findByText('INC-1001')
    await user.click(row)

    expect(await screen.findByText('Recorded Lifecycle Timeline')).toBeInTheDocument()
    expect(screen.getByText('Incident first observed')).toBeInTheDocument()
    expect(screen.getByText('T3')).toBeInTheDocument()
    expect(screen.getByText('Service recovered (cooldown started)')).toBeInTheDocument()
    expect(screen.getByText('T11')).toBeInTheDocument()
    expect(screen.getByText('Incident resolved')).toBeInTheDocument()
    expect(screen.getByText('T15')).toBeInTheDocument()
    expect(screen.getByText('Probable — Unconfirmed')).toBeInTheDocument()
  })

  it('filters recovery benchmarks across seeds 42, 77, 123 and All in BenchmarksPage', async () => {
    const user = userEvent.setup()
    const mkResult = (seed: number, name: string, optCost: number) => ({
      scenario_key: `sc-${seed}`,
      scenario_name: name,
      seed,
      before_unserved: 200,
      before_health: 95,
      optimized: {
        status: 'optimal',
        is_optimal: true,
        runtime_ms: 10,
        after_served: 1000,
        after_unserved: 0,
        after_health: 99,
        total_cost: optCost,
        violations: 0,
        infeasible_sources: [],
      },
      greedy: {
        status: 'feasible',
        runtime_ms: 0.4,
        after_served: 1000,
        after_unserved: 0,
        after_health: 99,
        total_cost: optCost + 50,
        violations: 0,
        infeasible_sources: [],
      },
      served_delta_opt_minus_greedy: 0,
      cost_delta_opt_minus_greedy: -50,
      outcome_summary: 'Tie on served; lower cost',
    })

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string) => {
        if (input.includes('/api/ml/evaluation')) {
          return new Response(
            JSON.stringify({ error_code: 'missing', message: 'ML missing' }),
            { status: 503 },
          )
        }
        return new Response(
          JSON.stringify({
            generated_at_utc: '2026-01-01T00:00:00Z',
            solver: 'HiGHS',
            allocation_policy: 'atomic',
            summary: {
              total_evaluations: 3,
              seeds: [42, 77, 123],
              optimized_beats_greedy_on_served: 0,
              greedy_beats_optimized_on_served: 0,
              ties_on_served: 3,
              ties_optimized_lower_cost: 3,
              ties_greedy_lower_cost: 0,
              exact_ties: 0,
              non_optimal_solver_runs: 0,
              total_recovery_violations: 0,
              optimized_avg_runtime_ms: 10,
              optimized_max_runtime_ms: 15,
              greedy_avg_runtime_ms: 0.4,
            },
            toy_shared_capacity_example: {
              exhaustive_optimal_restored: 200,
              optimized_restored: 200,
              greedy_restored: 120,
              optimized_unserved: 0,
              greedy_unserved: 80,
            },
            results: [
              mkResult(42, 'Scenario Alpha 42', 100),
              mkResult(77, 'Scenario Beta 77', 200),
              mkResult(123, 'Scenario Gamma 123', 300),
            ],
          }),
          { status: 200 },
        )
      }),
    )

    renderWithClient(<BenchmarksPage />)
    expect(await screen.findByText('Scenario Alpha 42')).toBeInTheDocument()
    expect(screen.queryByText('Scenario Beta 77')).not.toBeInTheDocument()
    expect(screen.getByText('4-Node Shared-Capacity Contention Experiment')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Seed 77' }))
    expect(screen.getByText('Scenario Beta 77')).toBeInTheDocument()
    expect(screen.queryByText('Scenario Alpha 42')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Seed 123' }))
    expect(screen.getByText('Scenario Gamma 123')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /All \(3\)/i }))
    expect(screen.getByText('Scenario Alpha 42')).toBeInTheDocument()
    expect(screen.getByText('Scenario Beta 77')).toBeInTheDocument()
    expect(screen.getByText('Scenario Gamma 123')).toBeInTheDocument()
  })
})
