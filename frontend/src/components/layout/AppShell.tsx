import { useState, type ReactNode } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  Activity,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Menu,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  StepForward,
  Wifi,
  WifiOff,
  Wrench,
  X,
} from 'lucide-react'
import { apiClient } from '../../api/client'
import { useHealthQuery } from '../../api/queries'
import { useNocStore } from '../../store/nocStore'
import type { NavTab } from '../../types/api'
import { formatSimTime } from '../../utils/format'

const NAV_ITEMS: Array<{ id: NavTab; label: string; icon: typeof Activity }> = [
  { id: 'overview', label: 'Overview', icon: Activity },
  { id: 'incidents', label: 'Incidents', icon: ShieldAlert },
  { id: 'self-healing', label: 'Self-Healing', icon: Wrench },
  { id: 'benchmarks', label: 'ML & Benchmarks', icon: Cpu },
]

const SPEED_OPTIONS = [
  { label: '0.5x', ms: 3000 },
  { label: '1x', ms: 1500 },
  { label: '2x', ms: 750 },
  { label: '4x', ms: 350 },
] as const

export function AppShell({
  children,
  onResync,
}: {
  children: ReactNode
  onResync: () => void
}) {
  const queryClient = useQueryClient()
  const activeTab = useNocStore((s) => s.activeTab)
  const setActiveTab = useNocStore((s) => s.setActiveTab)
  const sidebarCollapsed = useNocStore((s) => s.sidebarCollapsed)
  const toggleSidebar = useNocStore((s) => s.toggleSidebar)
  const wsState = useNocStore((s) => s.wsState)
  const simStatus = useNocStore((s) => s.simulationStatus)
  const tick = useNocStore((s) => s.tick)
  const simTimestamp = useNocStore((s) => s.simTimestamp)
  const summary = useNocStore((s) => s.summary)

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [confirmResetOpen, setConfirmResetOpen] = useState(false)
  const [controlError, setControlError] = useState<string | null>(null)

  const healthQuery = useHealthQuery()
  const health = healthQuery.data

  const controlMutation = useMutation({
    mutationFn: apiClient.controlSimulation,
    onSuccess: (updated) => {
      setControlError(null)
      useNocStore.setState({ simulationStatus: updated })
      void queryClient.invalidateQueries({ queryKey: ['health'] })
      void queryClient.invalidateQueries({ queryKey: ['topology'] })
      void queryClient.invalidateQueries({ queryKey: ['incidents'] })
      void queryClient.invalidateQueries({ queryKey: ['telemetry-history'] })
    },
    onError: (err: Error) => {
      setControlError(err.message)
    },
  })

  const isRunning = simStatus?.is_running ?? false
  const currentInterval = simStatus?.tick_interval_ms ?? 1500
  const activeIncidents = summary?.active_incident_count ?? 0

  const wsBadge =
    wsState === 'connected'
      ? { label: 'Live', color: 'text-status-healthy border-emerald-500/40 bg-emerald-500/10', icon: Wifi }
      : wsState === 'reconnecting' || wsState === 'connecting'
        ? { label: wsState === 'connecting' ? 'Connecting' : 'Reconnecting', color: 'text-status-degraded border-amber-500/40 bg-amber-500/10', icon: RefreshCw }
        : { label: 'Offline', color: 'text-status-outage border-red-500/40 bg-red-500/10', icon: WifiOff }
  const WsIcon = wsBadge.icon

  const handleResetConfirm = () => {
    setConfirmResetOpen(false)
    controlMutation.mutate({ action: 'reset', seed: simStatus?.seed ?? 42 })
  }

  return (
    <div className="min-h-screen bg-canvas text-text-primary flex">
      {/* Desktop collapsible sidebar */}
      <aside
        aria-label="Primary navigation"
        className={`hidden md:flex flex-col border-r border-border-subtle bg-surface shrink-0 transition-[width] duration-150 ${
          sidebarCollapsed ? 'w-16' : 'w-56'
        }`}
      >
        <div className="h-14 px-3.5 border-b border-border-subtle flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="h-7 w-7 rounded bg-accent-soft border border-accent/40 flex items-center justify-center shrink-0">
              <Activity className="h-4 w-4 text-accent" aria-hidden="true" />
            </div>
            {!sidebarCollapsed && (
              <div className="min-w-0">
                <div className="text-sm font-semibold tracking-tight text-text-primary truncate">
                  NetPulse AI
                </div>
                <div className="text-[10px] font-mono uppercase tracking-wider text-text-muted truncate">
                  NOC Twin
                </div>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={toggleSidebar}
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="p-1 rounded text-text-muted hover:text-text-primary hover:bg-surface-elevated focus-visible:outline-2 focus-visible:outline-accent"
          >
            {sidebarCollapsed ? (
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            ) : (
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        </div>

        <nav className="flex-1 p-2 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon
            const active = activeTab === item.id
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveTab(item.id)}
                aria-current={active ? 'page' : undefined}
                title={sidebarCollapsed ? item.label : undefined}
                className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-md text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-accent ${
                  active
                    ? 'bg-accent-soft text-text-primary border border-accent/40'
                    : 'text-text-secondary hover:text-text-primary hover:bg-surface-elevated border border-transparent'
                }`}
              >
                <Icon
                  className={`h-4 w-4 shrink-0 ${active ? 'text-accent' : 'text-text-muted'}`}
                  aria-hidden="true"
                />
                {!sidebarCollapsed && (
                  <span className="truncate flex-1 text-left">{item.label}</span>
                )}
                {!sidebarCollapsed && item.id === 'incidents' && activeIncidents > 0 && (
                  <span className="font-mono text-[10px] tabular-nums px-1.5 py-0.5 rounded bg-red-500/20 text-red-300 border border-red-500/30">
                    {activeIncidents}
                  </span>
                )}
              </button>
            )
          })}
        </nav>

        {!sidebarCollapsed && (
          <div className="p-3 border-t border-border-subtle space-y-2 text-[11px] text-text-muted">
            <div className="flex items-center justify-between">
              <span>Backend</span>
              <span
                className={
                  health?.status === 'ok'
                    ? 'text-status-healthy font-mono'
                    : health?.status === 'degraded'
                      ? 'text-status-degraded font-mono'
                      : 'text-status-outage font-mono'
                }
              >
                {health ? health.status.toUpperCase() : healthQuery.isError ? 'DOWN' : '...'}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span>ML Model</span>
              <span
                className={
                  health?.ml_model_loaded
                    ? 'text-status-healthy font-mono'
                    : 'text-status-degraded font-mono'
                }
              >
                {health?.ml_model_loaded ? 'READY' : 'DEGRADED'}
              </span>
            </div>
            <p className="pt-1 leading-relaxed text-[10px] text-text-muted border-t border-border-subtle">
              Simulated digital twin. All metrics are synthetic model estimates.
            </p>
          </div>
        )}
      </aside>

      {/* Mobile slide-over nav */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex">
          <div
            className="fixed inset-0 bg-black/60"
            onClick={() => setMobileMenuOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 bg-surface border-r border-border-subtle flex flex-col p-3 gap-2">
            <div className="flex items-center justify-between pb-2 border-b border-border-subtle">
              <span className="font-semibold text-sm flex items-center gap-2">
                <Activity className="h-4 w-4 text-accent" aria-hidden="true" />
                NetPulse AI
              </span>
              <button
                type="button"
                aria-label="Close navigation menu"
                onClick={() => setMobileMenuOpen(false)}
                className="p-1 text-text-muted hover:text-text-primary"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon
              const active = activeTab === item.id
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setActiveTab(item.id)
                    setMobileMenuOpen(false)
                  }}
                  className={`flex items-center gap-2.5 px-3 py-2 rounded-md text-sm font-medium ${
                    active
                      ? 'bg-accent-soft text-text-primary border border-accent/40'
                      : 'text-text-secondary hover:bg-surface-elevated'
                  }`}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  <span>{item.label}</span>
                </button>
              )
            })}
          </aside>
        </div>
      )}

      {/* Main content area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 border-b border-border-subtle bg-surface/95 px-3 sm:px-5 py-2.5 flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation menu"
              className="md:hidden p-1.5 rounded border border-border-subtle text-text-secondary hover:text-text-primary"
            >
              <Menu className="h-4 w-4" />
            </button>

            <span className="inline-flex items-center rounded border border-border-subtle bg-surface-elevated px-2 py-0.5 text-[10px] font-mono uppercase tracking-wider text-text-secondary">
              Simulated Digital Twin
            </span>

            <span
              className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-[11px] font-medium ${wsBadge.color}`}
              role="status"
            >
              <WsIcon className="h-3 w-3" aria-hidden="true" />
              <span>{wsBadge.label}</span>
            </span>

            {wsState !== 'connected' && (
              <button
                type="button"
                onClick={onResync}
                className="text-[11px] text-sky-400 hover:underline focus-visible:outline-2 focus-visible:outline-accent"
              >
                Resync
              </button>
            )}

            <div className="hidden lg:flex items-center gap-2 pl-2 border-l border-border-subtle text-xs font-mono tabular-nums text-text-secondary">
              <span>Tick {tick}</span>
              <span className="text-text-muted">•</span>
              <span className="text-text-muted">{formatSimTime(simTimestamp)}</span>
            </div>
          </div>

          {/* Global simulation controls */}
          <div className="flex items-center gap-1.5 flex-wrap">
            <button
              type="button"
              onClick={() =>
                controlMutation.mutate({ action: isRunning ? 'pause' : 'resume' })
              }
              disabled={controlMutation.isPending}
              className="inline-flex items-center gap-1.5 rounded border border-border-subtle bg-surface-elevated hover:border-border-strong px-2.5 py-1 text-xs font-medium text-text-primary disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-accent"
            >
              {isRunning ? (
                <>
                  <Pause className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
                  <span>Pause</span>
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                  <span>{tick === 0 ? 'Start' : 'Resume'}</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={() => controlMutation.mutate({ action: 'step' })}
              disabled={controlMutation.isPending}
              aria-label="Advance simulation by one tick"
              className="inline-flex items-center gap-1 rounded border border-border-subtle bg-surface-elevated hover:border-border-strong px-2 py-1 text-xs font-medium text-text-primary disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-accent"
            >
              <StepForward className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Step</span>
            </button>

            <label className="inline-flex items-center gap-1 text-xs text-text-muted">
              <span className="sr-only">Simulation speed</span>
              <select
                value={
                  SPEED_OPTIONS.some((o) => o.ms === currentInterval)
                    ? currentInterval
                    : 1500
                }
                onChange={(e) =>
                  controlMutation.mutate({
                    action: 'configure',
                    tick_interval_ms: Number(e.target.value),
                  })
                }
                className="rounded border border-border-subtle bg-surface-elevated px-2 py-1 text-xs font-mono text-text-primary focus-visible:outline-2 focus-visible:outline-accent"
              >
                {SPEED_OPTIONS.map((opt) => (
                  <option key={opt.ms} value={opt.ms}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>

            <button
              type="button"
              onClick={() => setConfirmResetOpen(true)}
              disabled={controlMutation.isPending}
              aria-label="Reset simulation"
              className="inline-flex items-center gap-1 rounded border border-border-subtle bg-surface-elevated hover:border-red-500/50 hover:text-red-300 px-2 py-1 text-xs font-medium text-text-secondary disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-accent"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Reset</span>
            </button>
          </div>
        </header>

        {controlError && (
          <div
            role="alert"
            className="mx-4 mt-3 rounded border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300 flex items-center justify-between gap-2"
          >
            <span>Simulation control error: {controlError}</span>
            <button
              type="button"
              onClick={() => setControlError(null)}
              className="text-red-200 hover:underline"
            >
              Dismiss
            </button>
          </div>
        )}

        {wsState !== 'connected' && summary && (
          <div className="mx-4 mt-3 rounded border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 text-xs text-amber-200">
            WebSocket disconnected — displayed telemetry may be stale (last tick: {summary.tick}).
          </div>
        )}

        <main className="flex-1 p-4 sm:p-5 min-w-0 max-w-[1600px] w-full mx-auto">
          {children}
        </main>
      </div>

      {/* Accessible confirmation dialog for simulation reset */}
      {confirmResetOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="reset-dialog-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
        >
          <div className="w-full max-w-md rounded-lg border border-border-strong bg-surface p-5 space-y-4">
            <h2 id="reset-dialog-title" className="text-base font-semibold text-text-primary">
              Reset simulation run?
            </h2>
            <p className="text-xs leading-relaxed text-text-secondary">
              This starts a new simulation run at tick 0 with seed{' '}
              <span className="font-mono text-text-primary">{simStatus?.seed ?? 42}</span>,
              clearing active scenarios and live allocations. Historical recovery and
              incident logs remain preserved in SQLite.
            </p>
            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmResetOpen(false)}
                className="rounded border border-border-subtle bg-surface-elevated px-3 py-1.5 text-xs font-medium text-text-secondary hover:text-text-primary"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleResetConfirm}
                className="rounded bg-accent hover:bg-accent-hover px-3 py-1.5 text-xs font-medium text-white"
              >
                Confirm Reset
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
