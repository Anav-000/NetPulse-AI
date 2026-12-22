import { beforeEach, describe, expect, it } from 'vitest'
import { useNocStore } from './nocStore'
import type { NetworkSummary, WsTelemetryMessage } from '../types/api'

function makeSummary(overrides: Partial<NetworkSummary> = {}): NetworkSummary {
  return {
    run_id: 'run-42-1-aaa',
    seed: 42,
    tick: 1,
    state_version: 2,
    sim_timestamp: '2026-01-01T00:05:00Z',
    total_towers: 30,
    healthy_towers: 29,
    degraded_towers: 0,
    congested_towers: 0,
    offline_towers: 1,
    total_capacity_users: 32000,
    total_native_demand: 15000,
    total_served_customers: 14500,
    total_unserved_customers: 500,
    total_redistributed_users: 0,
    estimated_degraded_customers: 0,
    estimated_affected_customers: 500,
    tower_availability_pct: 96.7,
    customer_service_availability_pct: 96.7,
    avg_latency_ms: 21.5,
    p95_latency_ms: 28.0,
    avg_packet_loss_pct: 0.08,
    network_health_score: 97.4,
    health_score_components: {},
    active_incidents_by_severity: { critical: 0, high: 1, medium: 0, low: 0 },
    active_incident_count: 1,
    recovered_incident_count: 0,
    resolved_incident_count: 0,
    synthetic_estimate_note: 'synthetic',
    ...overrides,
  }
}

function makeWsMsg(runId: string, stateVersion: number, tick: number): WsTelemetryMessage {
  return {
    type: 'telemetry_update',
    schema_version: '1.0',
    run_id: runId,
    state_version: stateVersion,
    tick,
    timestamp: '2026-01-01T00:05:00Z',
    simulation_status: {
      run_id: runId,
      seed: 42,
      tick,
      state_version: stateVersion,
      sim_timestamp: '2026-01-01T00:05:00Z',
      is_running: true,
      tick_interval_ms: 1500,
      ml_status: 'ready',
      ml_model_loaded: true,
      active_scenarios: [],
      active_allocation_count: 0,
      connected_ws_clients: 1,
      restart_policy: 'fresh',
    },
    summary: makeSummary({ run_id: runId, state_version: stateVersion, tick }),
    towers: [],
    incidents: [],
    active_allocations: [],
  }
}

describe('useNocStore state versioning and run isolation', () => {
  beforeEach(() => {
    useNocStore.getState().resetLiveState()
  })

  it('rejects stale out-of-order updates for the same run_id', () => {
    const ok1 = useNocStore.getState().applyWsMessage(makeWsMsg('run-1', 10, 5))
    expect(ok1).toBe(true)
    expect(useNocStore.getState().stateVersion).toBe(10)

    const stale = useNocStore.getState().applyWsMessage(makeWsMsg('run-1', 8, 4))
    expect(stale).toBe(false)
    expect(useNocStore.getState().stateVersion).toBe(10)
    expect(useNocStore.getState().tick).toBe(5)
  })

  it('clears history and stale preview when simulation run_id changes', () => {
    useNocStore.getState().applyWsMessage(makeWsMsg('run-1', 5, 2))
    useNocStore.getState().applyWsMessage(makeWsMsg('run-1', 6, 3))
    expect(useNocStore.getState().historyPoints).toHaveLength(2)

    useNocStore.setState({ previewBundle: {} as never })
    useNocStore.getState().applyWsMessage(makeWsMsg('run-2', 1, 0))

    expect(useNocStore.getState().runId).toBe('run-2')
    expect(useNocStore.getState().historyPoints).toHaveLength(1)
    expect(useNocStore.getState().previewBundle).toBeNull()
  })

  it('bounds history points to 60 entries', () => {
    for (let i = 1; i <= 75; i++) {
      useNocStore.getState().applyWsMessage(makeWsMsg('run-1', i, i))
    }
    expect(useNocStore.getState().historyPoints).toHaveLength(60)
    expect(useNocStore.getState().historyPoints[0]?.tick).toBe(16)
    expect(useNocStore.getState().liveMetricHistory).toHaveLength(60)
    expect(useNocStore.getState().liveMetricHistory[0]?.tick).toBe(16)
  })

  it('tracks real liveMetricHistory without fabricating entries and resets on run change', () => {
    expect(useNocStore.getState().liveMetricHistory).toHaveLength(0)

    const m1 = makeWsMsg('run-A', 10, 4)
    m1.summary = makeSummary({
      run_id: 'run-A',
      state_version: 10,
      tick: 4,
      network_health_score: 94.5,
      total_unserved_customers: 400,
    })
    useNocStore.getState().applyWsMessage(m1)

    // Same tick updated with higher state_version (e.g. post-recovery apply) replaces in place
    const m2 = makeWsMsg('run-A', 11, 4)
    m2.summary = makeSummary({
      run_id: 'run-A',
      state_version: 11,
      tick: 4,
      network_health_score: 98.9,
      total_unserved_customers: 0,
    })
    useNocStore.getState().applyWsMessage(m2)

    const hist = useNocStore.getState().liveMetricHistory
    expect(hist).toHaveLength(1)
    expect(hist[0]?.network_health_score).toBe(98.9)
    expect(hist[0]?.total_unserved_customers).toBe(0)

    // Out-of-order stale frame is rejected and does not overwrite metric history
    const stale = makeWsMsg('run-A', 9, 3)
    expect(useNocStore.getState().applyWsMessage(stale)).toBe(false)
    expect(useNocStore.getState().liveMetricHistory).toHaveLength(1)

    // Run change wipes prior run sparkline history completely
    const mNextRun = makeWsMsg('run-B', 1, 0)
    mNextRun.summary = makeSummary({
      run_id: 'run-B',
      state_version: 1,
      tick: 0,
      network_health_score: 100.0,
      total_unserved_customers: 0,
    })
    useNocStore.getState().applyWsMessage(mNextRun)
    const nextHist = useNocStore.getState().liveMetricHistory
    expect(nextHist).toHaveLength(1)
    expect(nextHist[0]?.tick).toBe(0)
    expect(nextHist[0]?.network_health_score).toBe(100.0)
  })
})
