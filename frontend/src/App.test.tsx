import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { App } from './App'
import { formatPct, formatRatioPct, formatUnit } from './utils/format'
import { useNocStore } from './store/nocStore'
import { SelfHealingPage } from './pages/SelfHealingPage'

// Minimal stub WebSocket so jsdom never attempts real connections.
class MockWebSocket {
  static OPEN = 1
  readyState = MockWebSocket.OPEN
  onopen: (() => void) | null = null
  onmessage: ((e: { data: string }) => void) | null = null
  onerror: (() => void) | null = null
  onclose: (() => void) | null = null
  send = vi.fn()
  close = vi.fn()
  constructor() {
    setTimeout(() => this.onopen?.(), 0)
  }
}

describe('format helpers handle null outage telemetry explicitly', () => {
  it('renders unavailable outage metrics as N/A instead of zero', () => {
    expect(formatUnit(null, 'ms')).toBe('N/A')
    expect(formatPct(null)).toBe('N/A')
    expect(formatRatioPct(null)).toBe('N/A')
    expect(formatUnit(24.5, 'ms', 1)).toBe('24.5 ms')
  })
})

describe('NetPulse AI dashboard integration tests', () => {
  beforeEach(() => {
    vi.stubGlobal('WebSocket', MockWebSocket)
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string) => {
        if (input.includes('/api/health')) {
          return new Response(
            JSON.stringify({
              status: 'degraded',
              app_name: 'NetPulse AI',
              version: '0.1.0',
              environment: 'test',
              simulation_mode: 'synthetic',
              default_seed: 42,
              database_connected: true,
              ml_model_loaded: false,
              ml_status: 'degraded_missing_artifact',
              ml_regenerate_command: 'regen',
              uptime_seconds: 1,
              timestamp: '2026-01-01T00:00:00Z',
            }),
            { status: 200 },
          )
        }
        if (input.includes('/api/scenarios')) {
          return new Response(JSON.stringify({ scenarios: [] }), { status: 200 })
        }
        if (input.includes('/api/recovery/history')) {
          return new Response(
            JSON.stringify({ run_id: null, all_runs: true, limit: 50, offset: 0, count: 0, items: [] }),
            { status: 200 },
          )
        }
        if (input.includes('/api/incidents')) {
          return new Response(
            JSON.stringify({ run_id: null, all_runs: false, status_filter: 'all', severity_filter: null, limit: 100, offset: 0, count: 0, items: [] }),
            { status: 200 },
          )
        }
        if (input.includes('/api/ml/evaluation')) {
          return new Response(
            JSON.stringify({ error_code: 'ml_evaluation_unavailable', message: 'ML artifact missing.' }),
            { status: 503 },
          )
        }
        if (input.includes('/api/recovery/benchmark/report')) {
          return new Response(
            JSON.stringify({ error_code: 'benchmark_report_unavailable', message: 'Benchmark missing.' }),
            { status: 503 },
          )
        }
        return new Response(
          JSON.stringify({ error_code: 'unavailable', message: 'Backend unreachable' }),
          { status: 503 },
        )
      }),
    )
    useNocStore.getState().resetLiveState()
    useNocStore.setState({ activeTab: 'overview' })
  })

  it('renders shell, navigates across all 4 views, and surfaces degraded ML & error states', async () => {
    const user = userEvent.setup()
    render(<App />)

    expect(screen.getByText('NetPulse AI')).toBeInTheDocument()
    expect(screen.getByText('Simulated Digital Twin')).toBeInTheDocument()

    // Navigate to Incidents (empty state)
    await user.click(screen.getByRole('button', { name: /Incidents/i }))
    expect(await screen.findByText(/No matching incidents/i)).toBeInTheDocument()

    // Navigate to Self-Healing (workflow controls + empty history)
    await user.click(screen.getByRole('button', { name: /Self-Healing/i }))
    expect(await screen.findByText(/Self-Healing Recovery Workflow/i)).toBeInTheDocument()
    expect(await screen.findByText(/No applied recovery events yet/i)).toBeInTheDocument()

    // Navigate to ML & Benchmarks (surfaces 503 unavailable state honestly; allow extra time for lazy chunk + retry)
    await user.click(screen.getByRole('button', { name: /ML & Benchmarks/i }))
    expect(
      await screen.findByText(/ML evaluation artifact unavailable/i, {}, { timeout: 5000 }),
    ).toBeInTheDocument()
    expect(
      await screen.findByText(/Recovery benchmark unavailable/i, {}, { timeout: 5000 }),
    ).toBeInTheDocument()
  })

  it('detects stale recovery preview on Self-Healing page and disables Apply', () => {
    useNocStore.setState({
      runId: 'run-42-1',
      stateVersion: 12,
      previewStrategy: 'optimized',
      previewBundle: {
        run_id: 'run-42-1',
        state_version: 9, // stale!
        tick: 3,
        is_simulation_paused: true,
        workflow_note: 'paused',
        comparison: {
          served_delta_opt_minus_greedy: 0,
          unserved_delta_opt_minus_greedy: 0,
          health_delta_opt_minus_greedy: 0,
          latency_delta_opt_minus_greedy_ms: 0,
          util_std_delta_opt_minus_greedy: 0,
          cost_delta_opt_minus_greedy: -100,
          outcome_summary: 'Tie on served; optimized lower cost',
        },
        optimized: {
          plan_id: 'PLN-OPT-9-aaa',
          run_id: 'run-42-1',
          state_version: 9,
          tick: 3,
          strategy: 'optimized',
          solver_status: 'optimal',
          is_optimal: true,
          solver_message: 'ok',
          solver_runtime_ms: 12.1,
          transfers: [
            {
              source_tower_id: 'TWR-001',
              target_tower_id: 'TWR-002',
              users: 200,
              purpose: 'unserved_restoration',
              distance_km: 1.5,
              estimated_cost: 300,
              projected_receiver_util: 0.72,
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
          before_metrics: {
            total_native_demand: 1000,
            total_served_customers: 800,
            total_unserved_customers: 200,
            estimated_degraded_customers: 0,
            estimated_affected_customers: 200,
            tower_availability_pct: 95,
            customer_service_availability_pct: 80,
            mean_latency_ms: 25,
            demand_weighted_latency_ms: 26,
            mean_packet_loss_pct: 0.1,
            peak_receiver_utilization: 0.6,
            utilization_std_dev: 0.1,
            network_health_score: 90,
          },
          after_metrics: {
            total_native_demand: 1000,
            total_served_customers: 1000,
            total_unserved_customers: 0,
            estimated_degraded_customers: 0,
            estimated_affected_customers: 0,
            tower_availability_pct: 95,
            customer_service_availability_pct: 100,
            mean_latency_ms: 27,
            demand_weighted_latency_ms: 28,
            mean_packet_loss_pct: 0.12,
            peak_receiver_utilization: 0.72,
            utilization_std_dev: 0.08,
            network_health_score: 97,
          },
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
          plan_id: 'PLN-GRD-9-bbb',
          run_id: 'run-42-1',
          state_version: 9,
          tick: 3,
          strategy: 'greedy',
          solver_status: 'feasible_non_optimal',
          is_optimal: false,
          solver_message: 'ok',
          solver_runtime_ms: 0.3,
          transfers: [],
          tower_deltas: [],
          total_unserved_demand_before: 200,
          total_restored_unserved_users: 200,
          total_proactive_moved_users: 0,
          total_reallocated_users: 200,
          remaining_unserved_users: 0,
          infeasible_sources: [],
          total_transfer_cost: 400,
          before_metrics: {
            total_native_demand: 1000,
            total_served_customers: 800,
            total_unserved_customers: 200,
            estimated_degraded_customers: 0,
            estimated_affected_customers: 200,
            tower_availability_pct: 95,
            customer_service_availability_pct: 80,
            mean_latency_ms: 25,
            demand_weighted_latency_ms: 26,
            mean_packet_loss_pct: 0.1,
            peak_receiver_utilization: 0.6,
            utilization_std_dev: 0.1,
            network_health_score: 90,
          },
          after_metrics: {
            total_native_demand: 1000,
            total_served_customers: 1000,
            total_unserved_customers: 0,
            estimated_degraded_customers: 0,
            estimated_affected_customers: 0,
            tower_availability_pct: 95,
            customer_service_availability_pct: 100,
            mean_latency_ms: 29,
            demand_weighted_latency_ms: 30,
            mean_packet_loss_pct: 0.15,
            peak_receiver_utilization: 0.8,
            utilization_std_dev: 0.12,
            network_health_score: 96,
          },
          constraint_check: {
            all_passed: true,
            recovery_induced_violations: 0,
            pre_existing_over_safe_towers: [],
            errors: [],
          },
          allocation_policy: 'atomic',
          explanation: [],
        },
      },
    })

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={qc}>
        <SelfHealingPage />
      </QueryClientProvider>,
    )

    expect(screen.getByText(/Stale preview — regenerate before applying/i)).toBeInTheDocument()
    const applyBtn = screen.getByRole('button', { name: /Apply Optimized/i })
    expect(applyBtn).toBeDisabled()
  })
})
