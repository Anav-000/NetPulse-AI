import { render } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { NetworkTopologyGraph } from './NetworkTopologyGraph'
import type { ActiveAllocation, TopologyEdge, TowerTelemetry, TransferEdge, ZoneId } from '../../types/api'

function makeTower(id: string, zone: ZoneId, x: number, y: number, status: TowerTelemetry['status'] = 'operational'): TowerTelemetry {
  return {
    tower_id: id,
    name: id,
    zone,
    lat: 28.6,
    lon: 77.2,
    x,
    y,
    tick: 1,
    sim_timestamp: '2026-01-01T00:00:00Z',
    status,
    max_capacity_users: 1000,
    radio_capacity_mbps: 500,
    backhaul_capacity_mbps: 500,
    native_offered_demand_users: 600,
    incoming_redistributed_users: 0,
    outgoing_redistributed_users: 0,
    offered_demand_users: 600,
    served_users: status === 'outage' ? 0 : 600,
    unserved_users: status === 'outage' ? 600 : 0,
    connected_users: status === 'outage' ? 0 : 600,
    utilization: status === 'outage' ? 0 : 0.6,
    offered_load_ratio: 0.6,
    latency_ms: status === 'outage' ? null : 22,
    packet_loss_pct: status === 'outage' ? null : 0.1,
    signal_strength_dbm: status === 'outage' ? null : -76,
    throughput_mbps: status === 'outage' ? null : 200,
    backhaul_utilization: status === 'outage' ? null : 0.4,
    tower_availability: status === 'outage' ? 0 : 1,
    is_anomaly: status === 'outage',
    anomaly_score: null,
    detection_method: status === 'outage' ? 'heartbeat' : null,
    neighbors: [],
  }
}

describe('NetworkTopologyGraph post-apply visibility regression', () => {
  it('keeps all nodes visible with explicit dimensions when transitioning from previewTransfers to activeAllocations', () => {
    const zones: ZoneId[] = [
      'core_cbd',
      'tech_corridor',
      'dense_residential',
      'transit_ring',
      'suburban_edge',
    ]
    const towers = Array.from({ length: 12 }, (_, i) =>
      makeTower(
        `TWR-${String(i + 1).padStart(3, '0')}`,
        zones[i % 5]!,
        (i % 4) * 180,
        Math.floor(i / 4) * 140,
        i === 0 ? 'outage' : 'operational',
      ),
    )
    const edges: TopologyEdge[] = [
      { source: 'TWR-001', target: 'TWR-002', distance_km: 1.2 },
      { source: 'TWR-001', target: 'TWR-003', distance_km: 1.5 },
    ]
    const preview: TransferEdge[] = [
      {
        source_tower_id: 'TWR-001',
        target_tower_id: 'TWR-002',
        users: 250,
        purpose: 'unserved_restoration',
        distance_km: 1.2,
        estimated_cost: 300,
        projected_receiver_util: 0.75,
      },
    ]
    const applied: ActiveAllocation[] = [
      {
        allocation_id: 'alloc-1',
        source_tower_id: 'TWR-001',
        target_tower_id: 'TWR-002',
        users: 250,
        created_at_tick: 1,
        note: 'applied',
      },
    ]

    const onSelect = vi.fn()
    const { container, rerender } = render(
      <NetworkTopologyGraph
        towers={towers}
        edges={edges}
        selectedTowerId={null}
        onSelectTower={onSelect}
        activeAllocations={[]}
        previewTransfers={preview}
      />,
    )

    // Pre-apply state: all nodes visible (not visibility: hidden).
    let nodeEls = container.querySelectorAll('.react-flow__node')
    expect(nodeEls.length).toBe(12)
    for (const el of Array.from(nodeEls)) {
      expect((el as HTMLElement).style.visibility).not.toBe('hidden')
    }

    // Transition simulating exact post-apply state on SelfHealingPage:
    // previewTransfers -> [] while activeAllocations gains applied allocation.
    rerender(
      <NetworkTopologyGraph
        towers={towers.map((t) =>
          t.tower_id === 'TWR-002'
            ? { ...t, incoming_redistributed_users: 250, utilization: 0.75 }
            : t,
        )}
        edges={edges}
        selectedTowerId={null}
        onSelectTower={onSelect}
        activeAllocations={applied}
        previewTransfers={[]}
      />,
    )

    nodeEls = container.querySelectorAll('.react-flow__node')
    expect(nodeEls.length).toBe(12)
    for (const el of Array.from(nodeEls)) {
      expect((el as HTMLElement).style.visibility).not.toBe('hidden')
    }
    expect(container.textContent).toContain('OUT')
    expect(container.textContent).toContain('IN')
  })
})
