import type { IncidentSeverity, TowerStatus, ZoneId } from '../types/api'

export const ZONE_LABELS: Record<ZoneId, string> = {
  core_cbd: 'Core CBD',
  tech_corridor: 'Tech Corridor',
  dense_residential: 'Dense Residential',
  transit_ring: 'Transit Ring',
  suburban_edge: 'Suburban Edge',
} as const

export const ZONE_COLORS: Record<ZoneId, string> = {
  core_cbd: '#38bdf8',
  tech_corridor: '#818cf8',
  dense_residential: '#34d399',
  transit_ring: '#fbbf24',
  suburban_edge: '#a78bfa',
} as const

export const STATUS_META: Record<
  TowerStatus,
  { label: string; color: string; bg: string; border: string }
> = {
  operational: {
    label: 'Healthy',
    color: '#10b981',
    bg: 'rgba(16, 185, 129, 0.14)',
    border: '#10b981',
  },
  degraded: {
    label: 'Degraded',
    color: '#f59e0b',
    bg: 'rgba(245, 158, 11, 0.14)',
    border: '#f59e0b',
  },
  congested: {
    label: 'Congested',
    color: '#f97316',
    bg: 'rgba(249, 115, 22, 0.14)',
    border: '#f97316',
  },
  outage: {
    label: 'Offline',
    color: '#ef4444',
    bg: 'rgba(239, 68, 68, 0.18)',
    border: '#ef4444',
  },
} as const

export const SEVERITY_META: Record<
  IncidentSeverity,
  { label: string; className: string }
> = {
  critical: {
    label: 'Critical',
    className: 'bg-red-500/15 text-red-400 border-red-500/40',
  },
  high: {
    label: 'High',
    className: 'bg-orange-500/15 text-orange-300 border-orange-500/40',
  },
  medium: {
    label: 'Medium',
    className: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
  },
  low: {
    label: 'Low',
    className: 'bg-sky-500/15 text-sky-300 border-sky-500/40',
  },
} as const

export const SCENARIO_LABELS: Record<string, string> = {
  congestion: 'Network Congestion',
  tower_outage: 'Tower Outage',
  traffic_spike: 'Sudden Traffic Spike',
  backhaul_degradation: 'Backhaul Degradation',
  signal_interference: 'Signal Interference',
  multi_tower_failure: 'Multi-Tower Failure',
} as const

export const CAUSE_LABELS: Record<string, string> = {
  tower_outage: 'Tower Outage',
  congestion: 'Congestion',
  backhaul_degradation: 'Backhaul Degradation',
  signal_interference: 'Signal Interference',
  unknown_anomaly: 'Unknown Anomaly',
} as const

export function formatNum(val: number | null | undefined, digits = 0): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A'
  return val.toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

export function formatPct(val: number | null | undefined, digits = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A'
  return `${val.toFixed(digits)}%`
}

export function formatRatioPct(val: number | null | undefined, digits = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A'
  return `${(val * 100).toFixed(digits)}%`
}

export function formatUnit(
  val: number | null | undefined,
  unit: string,
  digits = 1,
): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A'
  return `${val.toFixed(digits)} ${unit}`
}

export function formatSimTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toISOString().replace('T', ' ').slice(0, 19) + ' UTC'
}
