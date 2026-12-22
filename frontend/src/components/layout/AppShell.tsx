import { useEffect, useRef, useState, type ReactNode } from 'react'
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
import { Button } from '../ui/Primitives'

const NAV_ITEMS: Array<{ id: NavTab; label: string; description: string; icon: typeof Activity }> = [
  { id: 'overview', label: 'Overview', description: 'Live topology & telemetry', icon: Activity },
  { id: 'incidents', label: 'Incidents', description: 'Root cause & impact', icon: ShieldAlert },
  { id: 'self-healing', label: 'Self-Healing', description: 'MILP recovery workflow', icon: Wrench },
  { id: 'benchmarks', label: 'ML & Benchmarks', description: 'Held-out evaluation', icon: Cpu },
]

const SPEED_OPTIONS = [
  { label: '0.5×', ms: 3000 },
  { label: '1×', ms: 1500 },
  { label: '2×', ms: 750 },
  { label: '4×', ms: 350 },
] as const

/** Original geometric NetPulse AI emblem (lattice mast + pulse wave; zero carrier branding). */
function NetPulseLogo({ className = 'h-7 w-7' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className={`${className} shrink-0`}
    >
      <rect width="32" height="32" rx="7" fill="#101827" stroke="#253247" strokeWidth="1.5" />
      <path d="M16 7v18" stroke="#364761" strokeWidth="1.5" strokeLinecap="round" />
      <path
        d="M11.3 11.7a6.1 6.1 0 0 0 0 8.6M20.7 11.7a6.1 6.1 0 0 1 0 8.6"
        stroke="#22D3EE"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <path
        d="M6.5 16h5l2.2-5 3.6 10 2.2-5h6"
        stroke="#E52632"
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="16" cy="7" r="2" fill="#E52632" />
    </svg>
  )
}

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
  const cancelResetRef = useRef<HTMLButtonElement | null>(null)

  const healthQuery = useHealthQuery()
  const health = healthQuery.data

  // Close transient overlays with Escape and keep keyboard focus predictable.
  useEffect(() => {
    if (!mobileMenuOpen && !confirmResetOpen) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (confirmResetOpen) setConfirmResetOpen(false)
        else if (mobileMenuOpen) setMobileMenuOpen(false)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [mobileMenuOpen, confirmResetOpen])

  useEffect(() => {
    if (confirmResetOpen) {
      cancelResetRef.current?.focus()
    }
  }, [confirmResetOpen])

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
      ? {
          label: 'Live',
          color: 'text-emerald-300 border-emerald-500/40 bg-emerald-500/10',
          dotColor: 'bg-emerald-400',
          icon: Wifi,
        }
      : wsState === 'reconnecting' || wsState === 'connecting'
        ? {
            label: wsState === 'connecting' ? 'Connecting' : 'Reconnecting',
            color: 'text-amber-300 border-amber-500/40 bg-amber-500/10',
            dotColor: 'bg-amber-400',
            icon: RefreshCw,
          }
        : {
            label: 'Offline',
            color: 'text-red-300 border-red-500/40 bg-red-500/10',
            dotColor: 'bg-red-400',
            icon: WifiOff,
          }
  const WsIcon = wsBadge.icon

  const handleResetConfirm = () => {
    setConfirmResetOpen(false)
    controlMutation.mutate({ action: 'reset', seed: simStatus?.seed ?? 42 })
  }

  const renderStatusFooter = (compact = false) => (
    <div className="space-y-2 text-[11px] text-text-muted">
      <div className="flex items-center justify-between gap-2">
        <span>Backend API</span>
        <span
          className={`inline-flex items-center gap-1.5 font-mono text-[10px] font-medium ${
            health?.status === 'ok'
              ? 'text-status-healthy'
              : health?.status === 'degraded'
                ? 'text-status-degraded'
                : 'text-status-outage'
          }`}
        >
          <span
            aria-hidden="true"
            className={`h-1.5 w-1.5 rounded-full ${
              health?.status === 'ok'
                ? 'bg-status-healthy'
                : health?.status === 'degraded'
                  ? 'bg-status-degraded'
                  : 'bg-status-outage'
            }`}
          />
          {health ? health.status.toUpperCase() : healthQuery.isError ? 'DOWN' : 'WAIT'}
        </span>
      </div>
      <div className="flex items-center justify-between gap-2">
        <span>ML Detector</span>
        <span
          className={`inline-flex items-center gap-1.5 font-mono text-[10px] font-medium ${
            health?.ml_model_loaded ? 'text-status-healthy' : 'text-status-degraded'
          }`}
        >
          <span
            aria-hidden="true"
            className={`h-1.5 w-1.5 rounded-full ${
              health?.ml_model_loaded ? 'bg-status-healthy' : 'bg-status-degraded'
            }`}
          />
          {health?.ml_model_loaded ? 'READY' : 'DEGRADED'}
        </span>
      </div>
      {!compact && (
        <p className="pt-2 leading-relaxed text-[10px] text-text-muted border-t border-border-subtle">
          Simulated digital twin. All metrics are synthetic model estimates for demonstration.
        </p>
      )}
    </div>
  )

  return (
    <div className="min-h-screen bg-canvas text-text-primary flex">
      {/* Skip link for keyboard users */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[60] focus:rounded-md focus:bg-accent focus:px-3 focus:py-1.5 focus:text-xs focus:font-medium focus:text-white"
      >
        Skip to main content
      </a>

      {/* Sticky collapsible desktop sidebar */}
      <aside
        aria-label="Primary navigation"
        className={`hidden md:flex md:sticky md:top-0 md:h-screen flex-col border-r border-border-subtle bg-surface shrink-0 transition-[width] duration-150 ${
          sidebarCollapsed ? 'w-16' : 'w-60'
        }`}
      >
        <div className="h-14 px-3 border-b border-border-subtle flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <NetPulseLogo className="h-8 w-8" />
            {!sidebarCollapsed && (
              <div className="min-w-0 leading-tight">
                <div className="text-[14px] font-semibold tracking-tight text-text-primary truncate">
                  NetPulse AI
                </div>
                <div className="text-[10px] font-mono uppercase tracking-[0.12em] text-status-info truncate">
                  Assurance NOC
                </div>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={toggleSidebar}
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!sidebarCollapsed}
            className="p-1.5 rounded-md text-text-muted hover:text-text-primary hover:bg-surface-elevated transition-colors cursor-pointer"
          >
            {sidebarCollapsed ? (
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            ) : (
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto p-2.5 space-y-1">
          {!sidebarCollapsed && (
            <div className="px-2 pb-1 text-[10px] font-medium uppercase tracking-[0.1em] text-text-muted">
              Operations
            </div>
          )}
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
                className={`relative w-full flex items-center gap-2.5 ${
                  sidebarCollapsed ? 'justify-center px-2 py-2.5' : 'px-2.5 py-2'
                } rounded-md text-sm font-medium transition-colors cursor-pointer ${
                  active
                    ? 'bg-accent-soft text-text-primary border border-accent/35'
                    : 'text-text-secondary hover:text-text-primary hover:bg-surface-elevated border border-transparent'
                }`}
              >
                {active && (
                  <span
                    aria-hidden="true"
                    className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-accent"
                  />
                )}
                <Icon
                  className={`h-4 w-4 shrink-0 ${active ? 'text-accent' : 'text-text-muted'}`}
                  aria-hidden="true"
                />
                {!sidebarCollapsed && (
                  <div className="min-w-0 flex-1 text-left">
                    <div className="text-[13px] font-medium leading-tight truncate">
                      {item.label}
                    </div>
                    <div className="text-[10px] text-text-muted leading-tight truncate mt-0.5">
                      {item.description}
                    </div>
                  </div>
                )}
                {!sidebarCollapsed && item.id === 'incidents' && activeIncidents > 0 && (
                  <span
                    aria-label={`${activeIncidents} active incidents`}
                    className="font-mono text-[10px] tabular-nums px-1.5 py-0.5 rounded bg-red-500/20 text-red-200 border border-red-500/35 shrink-0"
                  >
                    {activeIncidents}
                  </span>
                )}
              </button>
            )
          })}
        </nav>

        <div className="p-3 border-t border-border-subtle shrink-0 bg-surface-overlay/50">
          {sidebarCollapsed ? (
            <div className="flex flex-col items-center gap-2" title="Backend & ML status">
              <span
                className={`h-2.5 w-2.5 rounded-full ${
                  health?.status === 'ok'
                    ? 'bg-status-healthy'
                    : health?.status === 'degraded'
                      ? 'bg-status-degraded'
                      : 'bg-status-outage'
                }`}
                aria-label={`Backend ${health?.status ?? 'unknown'}`}
              />
              <span
                className={`h-2.5 w-2.5 rounded-full ${
                  health?.ml_model_loaded ? 'bg-status-info' : 'bg-status-degraded'
                }`}
                aria-label={`ML model ${health?.ml_model_loaded ? 'ready' : 'degraded'}`}
              />
            </div>
          ) : (
            renderStatusFooter()
          )}
        </div>
      </aside>

      {/* Responsive mobile slide-over navigation */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-50 md:hidden flex"
          role="dialog"
          aria-modal="true"
          aria-label="Mobile navigation"
        >
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-[1px]"
            onClick={() => setMobileMenuOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-72 max-w-[82vw] bg-surface border-r border-border-strong flex flex-col noc-drawer-shadow">
            <div className="h-14 px-3.5 border-b border-border-subtle flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <NetPulseLogo className="h-7 w-7" />
                <div className="leading-tight">
                  <div className="text-sm font-semibold text-text-primary">NetPulse AI</div>
                  <div className="text-[10px] font-mono uppercase tracking-[0.12em] text-status-info">
                    Assurance NOC
                  </div>
                </div>
              </div>
              <button
                type="button"
                aria-label="Close navigation menu"
                onClick={() => setMobileMenuOpen(false)}
                className="p-1.5 rounded-md border border-border-subtle text-text-secondary hover:text-text-primary hover:bg-surface-elevated cursor-pointer"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            <nav className="flex-1 p-2.5 space-y-1 overflow-y-auto">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon
                const active = activeTab === item.id
                return (
                  <button
                    key={item.id}
                    type="button"
                    aria-current={active ? 'page' : undefined}
                    onClick={() => {
                      setActiveTab(item.id)
                      setMobileMenuOpen(false)
                    }}
                    className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-md text-left transition-colors cursor-pointer ${
                      active
                        ? 'bg-accent-soft text-text-primary border border-accent/35'
                        : 'text-text-secondary hover:bg-surface-elevated hover:text-text-primary border border-transparent'
                    }`}
                  >
                    <Icon
                      className={`h-4 w-4 shrink-0 ${active ? 'text-accent' : 'text-text-muted'}`}
                      aria-hidden="true"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-medium leading-tight">{item.label}</div>
                      <div className="text-[10px] text-text-muted leading-tight mt-0.5">
                        {item.description}
                      </div>
                    </div>
                    {item.id === 'incidents' && activeIncidents > 0 && (
                      <span className="font-mono text-[10px] tabular-nums px-1.5 py-0.5 rounded bg-red-500/20 text-red-200 border border-red-500/35">
                        {activeIncidents}
                      </span>
                    )}
                  </button>
                )
              })}
            </nav>

            <div className="p-3.5 border-t border-border-subtle bg-surface-overlay/60">
              {renderStatusFooter()}
            </div>
          </aside>
        </div>
      )}

      {/* Main content area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 min-h-14 border-b border-border-subtle bg-surface/95 backdrop-blur-sm px-3 sm:px-5 py-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 sm:gap-2.5 min-w-0 flex-wrap">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation menu"
              aria-expanded={mobileMenuOpen}
              className="md:hidden p-1.5 rounded-md border border-border-subtle bg-surface-elevated text-text-secondary hover:text-text-primary cursor-pointer"
            >
              <Menu className="h-4 w-4" aria-hidden="true" />
            </button>

            <span className="inline-flex items-center gap-1.5 rounded border border-border-strong/70 bg-surface-elevated px-2 py-1 text-[10px] font-mono uppercase tracking-[0.08em] text-text-secondary whitespace-nowrap">
              <span className="h-1.5 w-1.5 rounded-full bg-status-info" aria-hidden="true" />
              Simulated Digital Twin
            </span>

            <span
              className={`inline-flex items-center gap-1.5 rounded border px-2 py-1 text-[11px] font-medium whitespace-nowrap leading-none ${wsBadge.color}`}
              role="status"
            >
              <WsIcon className="h-3 w-3 shrink-0" aria-hidden="true" />
              <span>{wsBadge.label}</span>
            </span>

            {wsState !== 'connected' && (
              <button
                type="button"
                onClick={onResync}
                className="text-[11px] font-medium text-status-info hover:underline cursor-pointer"
              >
                Resync
              </button>
            )}

            {/* Tick readout kept visible across laptop/DPI-scaled widths (sm+) */}
            <div className="hidden sm:inline-flex items-center gap-2 pl-2.5 border-l border-border-subtle text-xs font-mono tabular-nums text-text-secondary whitespace-nowrap">
              <span className="inline-flex items-center gap-1.5">
                <span className="text-[10px] uppercase tracking-wider text-text-muted font-sans">
                  Tick
                </span>
                <span className="text-text-primary font-semibold">{tick}</span>
              </span>
              <span className="hidden xl:inline text-text-muted">•</span>
              <span className="hidden xl:inline text-text-muted text-[11px]">
                {formatSimTime(simTimestamp)}
              </span>
            </div>
          </div>

          {/* Persistent global simulation controls */}
          <div
            role="group"
            aria-label="Simulation controls"
            className="flex items-center gap-1.5 shrink-0"
          >
            <Button
              variant="secondary"
              size="xs"
              onClick={() =>
                controlMutation.mutate({ action: isRunning ? 'pause' : 'resume' })
              }
              disabled={controlMutation.isPending}
              className="min-w-[68px]"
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
            </Button>

            <Button
              variant="secondary"
              size="xs"
              onClick={() => controlMutation.mutate({ action: 'step' })}
              disabled={controlMutation.isPending}
              aria-label="Advance simulation by one tick"
            >
              <StepForward className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Step</span>
            </Button>

            <label className="inline-flex items-center">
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
                className="rounded border border-border-subtle bg-surface-elevated hover:border-border-strong px-2 py-1 text-[11px] font-mono tabular-nums text-text-primary cursor-pointer"
              >
                {SPEED_OPTIONS.map((opt) => (
                  <option key={opt.ms} value={opt.ms}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>

            <Button
              variant="secondary"
              size="xs"
              onClick={() => setConfirmResetOpen(true)}
              disabled={controlMutation.isPending}
              aria-label="Reset simulation"
              className="hover:border-red-500/50 hover:text-red-200"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Reset</span>
            </Button>
          </div>
        </header>

        {controlError && (
          <div
            role="alert"
            className="mx-4 mt-3 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-200 flex items-center justify-between gap-2"
          >
            <span>Simulation control error: {controlError}</span>
            <button
              type="button"
              onClick={() => setControlError(null)}
              className="text-red-100 font-medium hover:underline cursor-pointer"
            >
              Dismiss
            </button>
          </div>
        )}

        {wsState !== 'connected' && summary && (
          <div
            role="status"
            className="mx-4 mt-3 rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 text-xs text-amber-200"
          >
            WebSocket disconnected — displayed telemetry may be stale (last tick:{' '}
            <span className="font-mono tabular-nums">{summary.tick}</span>).
          </div>
        )}

        <main
          id="main-content"
          className="flex-1 p-3.5 sm:p-5 min-w-0 max-w-[1680px] w-full mx-auto"
        >
          {children}
        </main>
      </div>

      {/* Accessible confirmation dialog for simulation reset */}
      {confirmResetOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="reset-dialog-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-[1px] p-4"
        >
          <div className="w-full max-w-md rounded-lg border border-border-strong bg-surface p-5 space-y-4 noc-drawer-shadow">
            <h2 id="reset-dialog-title" className="text-base font-semibold text-text-primary">
              Reset simulation run?
            </h2>
            <p className="text-xs leading-relaxed text-text-secondary">
              This starts a new simulation run at tick 0 with seed{' '}
              <span className="font-mono text-text-primary">{simStatus?.seed ?? 42}</span>,
              clearing active scenarios, live sparkline history, and live allocations.
              Historical recovery and incident logs remain preserved in SQLite.
            </p>
            <div className="flex items-center justify-end gap-2">
              <Button
                ref={cancelResetRef}
                variant="secondary"
                onClick={() => setConfirmResetOpen(false)}
              >
                Cancel
              </Button>
              <Button variant="primary" onClick={handleResetConfirm}>
                Confirm Reset
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
