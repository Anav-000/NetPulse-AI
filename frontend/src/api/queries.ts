import { useQuery } from '@tanstack/react-query'
import { apiClient } from '../api/client'

export function useHealthQuery() {
  return useQuery({
    queryKey: ['health'],
    queryFn: apiClient.getHealth,
    refetchInterval: 10000,
  })
}

export function useTopologyQuery() {
  return useQuery({
    queryKey: ['topology'],
    queryFn: apiClient.getTopology,
    staleTime: 10000,
  })
}

export function useNetworkHistoryQuery(limit = 40) {
  return useQuery({
    queryKey: ['telemetry-history', 'network', limit],
    queryFn: () => apiClient.getTelemetryHistory({ limit }),
    staleTime: 5000,
  })
}

export function useTowerDetailQuery(towerId: string | null) {
  return useQuery({
    queryKey: ['tower-detail', towerId],
    queryFn: () => apiClient.getTowerDetail(towerId as string, 30),
    enabled: towerId !== null,
    refetchInterval: 3000,
  })
}

export function useScenariosQuery() {
  return useQuery({
    queryKey: ['scenarios'],
    queryFn: apiClient.getScenarios,
    staleTime: 60000,
  })
}

export function useIncidentsQuery(params: {
  status?: string
  severity?: string
  allRuns?: boolean
}) {
  return useQuery({
    queryKey: ['incidents', params.status ?? 'all', params.severity ?? '', Boolean(params.allRuns)],
    queryFn: () => apiClient.getIncidents(params),
    refetchInterval: 4000,
  })
}

export function useRecoveryHistoryQuery() {
  return useQuery({
    queryKey: ['recovery-history'],
    queryFn: () => apiClient.getRecoveryHistory(true),
    refetchInterval: 6000,
  })
}

export function useMlEvaluationQuery() {
  return useQuery({
    queryKey: ['ml-evaluation'],
    queryFn: apiClient.getMlEvaluation,
    staleTime: 60000,
    retry: 1,
  })
}

export function useBenchmarkReportQuery() {
  return useQuery({
    queryKey: ['benchmark-report'],
    queryFn: apiClient.getBenchmarkReport,
    staleTime: 60000,
    retry: 1,
  })
}
