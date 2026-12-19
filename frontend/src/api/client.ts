import type {
  ApiErrorPayload,
  BenchmarkReportResponse,
  HealthResponse,
  IncidentRecord,
  IncidentsResponse,
  MlEvaluationResponse,
  NetworkSummary,
  OptimizationStrategy,
  RecoveryApplyResponse,
  RecoveryHistoryResponse,
  RecoveryPreviewResponse,
  ScenarioCatalogItem,
  ScenarioType,
  SimulationStatus,
  TelemetryHistoryResponse,
  TopologyResponse,
  TowerDetailResponse,
} from '../types/api'

export class ApiError extends Error {
  status: number
  errorCode: string
  details: Record<string, unknown>

  constructor(status: number, payload: ApiErrorPayload) {
    super(payload.message)
    this.name = 'ApiError'
    this.status = status
    this.errorCode = payload.error_code
    this.details = payload.details ?? {}
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  })

  if (!response.ok) {
    let payload: ApiErrorPayload = {
      error_code: `http_${response.status}`,
      message: `Request failed with status ${response.status}`,
    }
    try {
      const body = (await response.json()) as Partial<ApiErrorPayload>
      if (body && typeof body.message === 'string') {
        payload = {
          error_code: body.error_code ?? `http_${response.status}`,
          message: body.message,
          details: body.details,
        }
      }
    } catch {
      // keep fallback envelope
    }
    throw new ApiError(response.status, payload)
  }

  return (await response.json()) as T
}

export const apiClient = {
  getHealth: () => requestJson<HealthResponse>('/api/health'),
  getSummary: () => requestJson<NetworkSummary>('/api/network/summary'),
  getTopology: () => requestJson<TopologyResponse>('/api/network/topology'),
  getTowerDetail: (towerId: string, historyLimit = 40) =>
    requestJson<TowerDetailResponse>(
      `/api/towers/${encodeURIComponent(towerId)}?history_limit=${historyLimit}`,
    ),
  getTelemetryHistory: (params?: { towerId?: string; limit?: number; offset?: number }) => {
    const q = new URLSearchParams()
    if (params?.towerId) q.set('tower_id', params.towerId)
    if (params?.limit) q.set('limit', String(params.limit))
    if (params?.offset) q.set('offset', String(params.offset))
    return requestJson<TelemetryHistoryResponse>(`/api/telemetry/history?${q.toString()}`)
  },
  getIncidents: (params?: {
    status?: string
    severity?: string
    allRuns?: boolean
    limit?: number
  }) => {
    const q = new URLSearchParams()
    if (params?.status) q.set('status', params.status)
    if (params?.severity) q.set('severity', params.severity)
    if (params?.allRuns) q.set('all_runs', 'true')
    if (params?.limit) q.set('limit', String(params.limit))
    return requestJson<IncidentsResponse>(`/api/incidents?${q.toString()}`)
  },
  getIncidentDetail: (incidentId: string) =>
    requestJson<IncidentRecord>(`/api/incidents/${encodeURIComponent(incidentId)}`),
  getScenarios: () =>
    requestJson<{ scenarios: ScenarioCatalogItem[] }>('/api/scenarios'),
  getSimulationStatus: () => requestJson<SimulationStatus>('/api/simulation/status'),
  controlSimulation: (body: {
    action: 'start' | 'pause' | 'resume' | 'step' | 'reset' | 'configure'
    seed?: number
    tick_interval_ms?: number
  }) =>
    requestJson<SimulationStatus>('/api/simulation/control', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  injectScenario: (body: {
    scenario_type: ScenarioType
    target_tower_ids?: string[]
    severity: number
    duration_ticks: number
  }) =>
    requestJson<{
      scenario: Record<string, unknown>
      run_id: string
      state_version: number
      summary: NetworkSummary
    }>('/api/simulation/scenario', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  clearScenarios: (scenarioId?: string) =>
    requestJson<{
      removed: number
      run_id: string
      state_version: number
      summary: NetworkSummary
    }>('/api/simulation/scenario/clear', {
      method: 'POST',
      body: JSON.stringify({ scenario_id: scenarioId ?? null }),
    }),
  getMlEvaluation: () => requestJson<MlEvaluationResponse>('/api/ml/evaluation'),
  previewRecovery: (allowDegradedOffload = true) =>
    requestJson<RecoveryPreviewResponse>('/api/recovery/preview', {
      method: 'POST',
      body: JSON.stringify({ allow_degraded_offload: allowDegradedOffload }),
    }),
  applyRecovery: (body: {
    plan_id: string
    strategy: OptimizationStrategy
    idempotency_key: string
  }) =>
    requestJson<RecoveryApplyResponse>('/api/recovery/apply', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  getRecoveryHistory: (allRuns = true) =>
    requestJson<RecoveryHistoryResponse>(
      `/api/recovery/history?all_runs=${allRuns ? 'true' : 'false'}&limit=50`,
    ),
  getBenchmarkReport: () =>
    requestJson<BenchmarkReportResponse>('/api/recovery/benchmark/report'),
}
