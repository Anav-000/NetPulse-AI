import { create } from 'zustand'
import type {
  ActiveAllocation,
  IncidentRecord,
  NavTab,
  NetworkHistoryPoint,
  NetworkSummary,
  RecoveryPreviewResponse,
  SimulationStatus,
  TopologyEdge,
  TowerTelemetry,
  WsTelemetryMessage,
} from '../types/api'

export type WsConnectionState =
  | 'connecting'
  | 'connected'
  | 'reconnecting'
  | 'disconnected'

const MAX_HISTORY_POINTS = 60

export interface LiveMetricPoint {
  tick: number
  state_version: number
  network_health_score: number
  tower_availability_pct: number
  customer_service_availability_pct: number
  total_served_customers: number
  total_unserved_customers: number
  critical_incidents: number
}

interface NocStoreState {
  activeTab: NavTab
  sidebarCollapsed: boolean
  selectedTowerId: string | null
  selectedIncidentId: string | null

  wsState: WsConnectionState
  lastMessageAt: number | null

  runId: string | null
  stateVersion: number
  tick: number
  simTimestamp: string | null

  summary: NetworkSummary | null
  towers: TowerTelemetry[]
  edges: TopologyEdge[]
  incidents: IncidentRecord[]
  activeAllocations: ActiveAllocation[]
  simulationStatus: SimulationStatus | null
  historyPoints: NetworkHistoryPoint[]
  liveMetricHistory: LiveMetricPoint[]

  previewBundle: RecoveryPreviewResponse | null
  previewStrategy: 'optimized' | 'greedy'

  setActiveTab: (tab: NavTab) => void
  toggleSidebar: () => void
  setSelectedTowerId: (towerId: string | null) => void
  setSelectedIncidentId: (incidentId: string | null) => void
  setWsState: (state: WsConnectionState) => void
  setEdges: (edges: TopologyEdge[]) => void
  setHistorySeed: (points: NetworkHistoryPoint[]) => void
  setPreviewBundle: (bundle: RecoveryPreviewResponse | null) => void
  setPreviewStrategy: (strategy: 'optimized' | 'greedy') => void
  hydrateTopology: (data: {
    run_id: string
    state_version: number
    tick: number
    towers: TowerTelemetry[]
    edges: TopologyEdge[]
    active_allocations: ActiveAllocation[]
  }) => void
  applyWsMessage: (msg: WsTelemetryMessage) => boolean
  resetLiveState: () => void
}

function appendHistoryPoint(
  prev: NetworkHistoryPoint[],
  summary: NetworkSummary,
): NetworkHistoryPoint[] {
  const point: NetworkHistoryPoint = {
    run_id: summary.run_id,
    tick: summary.tick,
    sim_timestamp: summary.sim_timestamp,
    total_native_demand: summary.total_native_demand,
    total_served_users: summary.total_served_customers,
    total_unserved_users: summary.total_unserved_customers,
    avg_utilization:
      summary.total_capacity_users > 0
        ? summary.total_served_customers / summary.total_capacity_users
        : 0,
    avg_latency_ms: summary.avg_latency_ms,
    avg_packet_loss_pct: summary.avg_packet_loss_pct,
    outage_towers: summary.offline_towers,
    anomalies: summary.active_incident_count,
  }
  const existingIdx = prev.findIndex((p) => p.tick === point.tick)
  const next =
    existingIdx >= 0
      ? prev.map((p, idx) => (idx === existingIdx ? point : p))
      : [...prev, point].sort((a, b) => a.tick - b.tick)
  return next.slice(-MAX_HISTORY_POINTS)
}

function appendLiveMetricPoint(
  prev: LiveMetricPoint[],
  summary: NetworkSummary,
): LiveMetricPoint[] {
  const point: LiveMetricPoint = {
    tick: summary.tick,
    state_version: summary.state_version,
    network_health_score: summary.network_health_score,
    tower_availability_pct: summary.tower_availability_pct,
    customer_service_availability_pct: summary.customer_service_availability_pct,
    total_served_customers: summary.total_served_customers,
    total_unserved_customers: summary.total_unserved_customers,
    critical_incidents: summary.active_incidents_by_severity?.critical ?? 0,
  }
  const existingIdx = prev.findIndex((p) => p.tick === point.tick)
  const next =
    existingIdx >= 0
      ? prev.map((p, idx) => (idx === existingIdx ? point : p))
      : [...prev, point].sort((a, b) => a.tick - b.tick)
  return next.slice(-MAX_HISTORY_POINTS)
}

export const useNocStore = create<NocStoreState>((set, get) => ({
  activeTab: 'overview',
  sidebarCollapsed: false,
  selectedTowerId: null,
  selectedIncidentId: null,

  wsState: 'connecting',
  lastMessageAt: null,

  runId: null,
  stateVersion: -1,
  tick: 0,
  simTimestamp: null,

  summary: null,
  towers: [],
  edges: [],
  incidents: [],
  activeAllocations: [],
  simulationStatus: null,
  historyPoints: [],
  liveMetricHistory: [],

  previewBundle: null,
  previewStrategy: 'optimized',

  setActiveTab: (activeTab) => set({ activeTab }),
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  setSelectedTowerId: (selectedTowerId) => set({ selectedTowerId }),
  setSelectedIncidentId: (selectedIncidentId) => set({ selectedIncidentId }),
  setWsState: (wsState) => set({ wsState }),
  setEdges: (edges) => set({ edges }),
  setHistorySeed: (points) =>
    set({ historyPoints: points.slice(-MAX_HISTORY_POINTS) }),
  setPreviewBundle: (previewBundle) => set({ previewBundle }),
  setPreviewStrategy: (previewStrategy) => set({ previewStrategy }),

  hydrateTopology: (data) => {
    const state = get()
    if (state.runId === data.run_id && data.state_version < state.stateVersion) {
      return
    }
    set({
      runId: data.run_id,
      stateVersion: data.state_version,
      tick: data.tick,
      towers: data.towers,
      edges: data.edges,
      activeAllocations: data.active_allocations,
    })
  },

  applyWsMessage: (msg) => {
    const cur = get()
    if (msg.type === 'simulation_status') {
      set({
        simulationStatus: msg.simulation_status,
        lastMessageAt: Date.now(),
      })
      return true
    }

    const incomingRunId = msg.run_id ?? msg.simulation_status.run_id
    const incomingVersion = msg.state_version ?? msg.simulation_status.state_version

    // Reject stale or out-of-order frames for the SAME simulation run.
    if (cur.runId === incomingRunId && incomingVersion < cur.stateVersion) {
      return false
    }

    const runChanged = cur.runId !== null && cur.runId !== incomingRunId
    const nextHistory = msg.summary
      ? appendHistoryPoint(runChanged ? [] : cur.historyPoints, msg.summary)
      : runChanged
        ? []
        : cur.historyPoints

    const nextLiveMetricHistory = msg.summary
      ? appendLiveMetricPoint(runChanged ? [] : cur.liveMetricHistory, msg.summary)
      : runChanged
        ? []
        : cur.liveMetricHistory

    // Clear outdated preview automatically when the simulation run changes.
    const nextPreview = runChanged ? null : cur.previewBundle

    set({
      runId: incomingRunId,
      stateVersion: incomingVersion,
      tick: msg.tick ?? msg.simulation_status.tick,
      simTimestamp: msg.timestamp,
      simulationStatus: msg.simulation_status,
      summary: msg.summary ?? (runChanged ? null : cur.summary),
      towers: msg.towers ?? (runChanged ? [] : cur.towers),
      incidents: msg.incidents ?? (runChanged ? [] : cur.incidents),
      activeAllocations:
        msg.active_allocations ?? (runChanged ? [] : cur.activeAllocations),
      historyPoints: nextHistory,
      liveMetricHistory: nextLiveMetricHistory,
      previewBundle: nextPreview,
      selectedIncidentId: runChanged ? null : cur.selectedIncidentId,
      lastMessageAt: Date.now(),
    })
    return true
  },

  resetLiveState: () =>
    set({
      runId: null,
      stateVersion: -1,
      tick: 0,
      simTimestamp: null,
      summary: null,
      towers: [],
      incidents: [],
      activeAllocations: [],
      historyPoints: [],
      liveMetricHistory: [],
      previewBundle: null,
      selectedIncidentId: null,
    }),
}))
