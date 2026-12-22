import { useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  RefreshCw,
  Search,
  ShieldAlert,
  X,
} from 'lucide-react'
import { useIncidentsQuery } from '../api/queries'
import { useNocStore } from '../store/nocStore'
import type { IncidentRecord, IncidentStatus } from '../types/api'
import { CAUSE_LABELS, SEVERITY_META, formatNum } from '../utils/format'
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  Panel,
} from '../components/ui/Primitives'

const STATUS_DISPLAY: Record<
  IncidentStatus,
  { label: string; detail: string; className: string; icon: typeof AlertTriangle }
> = {
  active: {
    label: 'Active',
    detail: 'Fault ongoing',
    className: 'bg-red-500/15 text-red-200 border-red-500/40',
    icon: AlertTriangle,
  },
  recovered: {
    label: 'Recovered',
    detail: 'Service restored (cooldown)',
    className: 'bg-amber-500/15 text-amber-200 border-amber-500/40',
    icon: RefreshCw,
  },
  resolved: {
    label: 'Resolved',
    detail: 'Physical fault cleared',
    className: 'bg-emerald-500/15 text-emerald-200 border-emerald-500/40',
    icon: CheckCircle2,
  },
}

interface TimelineMilestone {
  key: string
  tickLabel: string
  title: string
  detail: string
  tone: 'critical' | 'warning' | 'healthy' | 'info'
}

/** Builds an honest milestone timeline strictly from recorded IncidentRecord fields. */
function buildIncidentTimeline(inc: IncidentRecord): TimelineMilestone[] {
  const items: TimelineMilestone[] = [
    {
      key: 'first',
      tickLabel: `T${inc.first_seen_tick}`,
      title: 'Incident first observed',
      detail: `Detected via ${inc.detection_method} on ${inc.tower_ids.join(', ')}.`,
      tone: 'critical',
    },
  ]

  if (inc.cause_history.length > 1) {
    items.push({
      key: 'causes',
      tickLabel: 'Shift',
      title: 'Probable cause updated',
      detail: inc.cause_history.map((c) => CAUSE_LABELS[c] ?? c).join(' → '),
      tone: 'info',
    })
  }

  if (inc.last_seen_tick > inc.first_seen_tick || inc.occurrence_count > 1) {
    items.push({
      key: 'last',
      tickLabel: `T${inc.last_seen_tick}`,
      title: 'Latest anomalous observation',
      detail: `${inc.occurrence_count} deduplicated observation(s) recorded (peak ${formatNum(inc.peak_affected_customers)} affected).`,
      tone: inc.status === 'active' ? 'critical' : 'info',
    })
  }

  if (inc.recovered_at_tick !== null) {
    items.push({
      key: 'recovered',
      tickLabel: `T${inc.recovered_at_tick}`,
      title: 'Service recovered (cooldown started)',
      detail: `${inc.consecutive_normal_ticks} consecutive normal tick(s) observed.`,
      tone: 'warning',
    })
  } else if (inc.status === 'active' && inc.consecutive_normal_ticks > 0) {
    items.push({
      key: 'cooldown',
      tickLabel: `T${inc.last_seen_tick}`,
      title: 'Awaiting recovery confirmation',
      detail: `${inc.consecutive_normal_ticks} consecutive normal tick(s) recorded so far.`,
      tone: 'warning',
    })
  }

  if (inc.resolved_at_tick !== null) {
    items.push({
      key: 'resolved',
      tickLabel: `T${inc.resolved_at_tick}`,
      title: 'Incident resolved',
      detail: 'Normal telemetry persisted through the confirmation cooldown window.',
      tone: 'healthy',
    })
  }

  return items
}

export function IncidentsPage() {
  const summary = useNocStore((s) => s.summary)
  const selectedId = useNocStore((s) => s.selectedIncidentId)
  const setSelectedId = useNocStore((s) => s.setSelectedIncidentId)

  const [statusFilter, setStatusFilter] = useState<'all' | IncidentStatus>('all')
  const [severityFilter, setSeverityFilter] = useState<string>('')
  const [causeFilter, setCauseFilter] = useState<string>('')
  const [search, setSearch] = useState('')
  const [allRuns, setAllRuns] = useState(false)

  useEffect(() => {
    if (!selectedId) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSelectedId(null)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [selectedId, setSelectedId])

  const incQuery = useIncidentsQuery({
    status: statusFilter,
    severity: severityFilter || undefined,
    allRuns,
  })

  const filtered = useMemo(() => {
    const items = incQuery.data?.items ?? []
    const q = search.trim().toLowerCase()
    return items.filter((inc) => {
      if (causeFilter && inc.probable_cause !== causeFilter) return false
      if (!q) return true
      return (
        inc.incident_id.toLowerCase().includes(q) ||
        inc.tower_ids.some((tid) => tid.toLowerCase().includes(q)) ||
        inc.probable_cause.toLowerCase().includes(q)
      )
    })
  }, [incQuery.data?.items, causeFilter, search])

  const selected: IncidentRecord | null = useMemo(
    () =>
      selectedId
        ? filtered.find((i) => i.incident_id === selectedId) ??
          (incQuery.data?.items ?? []).find((i) => i.incident_id === selectedId) ??
          null
        : null,
    [filtered, incQuery.data?.items, selectedId],
  )

  const sevCounts = summary?.active_incidents_by_severity ?? {}
  const p1 = sevCounts.critical ?? 0
  const p2 = sevCounts.high ?? 0
  const p3 = sevCounts.medium ?? 0
  const p4 = sevCounts.low ?? 0
  const sevTotal = p1 + p2 + p3 + p4

  const hasFilters =
    search.trim().length > 0 ||
    statusFilter !== 'all' ||
    severityFilter !== '' ||
    causeFilter !== '' ||
    allRuns

  const clearFilters = () => {
    setSearch('')
    setStatusFilter('all')
    setSeverityFilter('')
    setCauseFilter('')
    setAllRuns(false)
  }

  return (
    <div className="space-y-4">
      {/* KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
        <KpiCard
          label="Active Incidents"
          value={String(summary?.active_incident_count ?? 0)}
          sublabel={`${summary?.recovered_incident_count ?? 0} cooldown • ${summary?.resolved_incident_count ?? 0} resolved`}
          tone={(summary?.active_incident_count ?? 0) > 0 ? 'warning' : 'healthy'}
          icon={<ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />}
        />
        <KpiCard
          label="Critical (P1)"
          value={String(p1)}
          sublabel="Immediate action"
          tone={p1 > 0 ? 'critical' : 'default'}
        />
        <KpiCard
          label="High (P2)"
          value={String(p2)}
          sublabel="Major degradation"
          tone={p2 > 0 ? 'warning' : 'default'}
        />
        <KpiCard label="Medium (P3)" value={String(p3)} sublabel="Localized impact" />
        <KpiCard label="Low (P4)" value={String(p4)} sublabel="Watch / advisory" />
      </div>

      {/* Proportional Severity Distribution Bar */}
      <section className="noc-card rounded-lg px-4 py-3 space-y-2">
        <div className="flex items-center justify-between gap-2 flex-wrap text-xs">
          <span className="font-semibold text-text-primary">
            Active Severity Distribution
          </span>
          <span className="font-mono text-[11px] tabular-nums text-text-secondary">
            {sevTotal} active incident{sevTotal === 1 ? '' : 's'}
          </span>
        </div>
        {sevTotal === 0 ? (
          <div className="h-2.5 w-full rounded-full bg-surface-elevated overflow-hidden border border-border-subtle/70 flex items-center justify-center">
            <span className="sr-only">No active incidents</span>
          </div>
        ) : (
          <div
            className="h-3 w-full rounded-full bg-surface-elevated overflow-hidden flex border border-border-subtle/70"
            role="img"
            aria-label={`Severity distribution: ${p1} critical, ${p2} high, ${p3} medium, ${p4} low`}
          >
            {p1 > 0 && (
              <div
                style={{ width: `${(p1 / sevTotal) * 100}%` }}
                className="bg-red-500 h-full transition-[width] duration-150"
                title={`Critical (P1): ${p1}`}
              />
            )}
            {p2 > 0 && (
              <div
                style={{ width: `${(p2 / sevTotal) * 100}%` }}
                className="bg-orange-500 h-full transition-[width] duration-150"
                title={`High (P2): ${p2}`}
              />
            )}
            {p3 > 0 && (
              <div
                style={{ width: `${(p3 / sevTotal) * 100}%` }}
                className="bg-amber-400 h-full transition-[width] duration-150"
                title={`Medium (P3): ${p3}`}
              />
            )}
            {p4 > 0 && (
              <div
                style={{ width: `${(p4 / sevTotal) * 100}%` }}
                className="bg-cyan-400 h-full transition-[width] duration-150"
                title={`Low (P4): ${p4}`}
              />
            )}
          </div>
        )}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] font-mono tabular-nums text-text-secondary">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm bg-red-500" aria-hidden="true" />
            P1: {p1}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm bg-orange-500" aria-hidden="true" />
            P2: {p2}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm bg-amber-400" aria-hidden="true" />
            P3: {p3}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm bg-cyan-400" aria-hidden="true" />
            P4: {p4}
          </span>
        </div>
      </section>

      <Panel
        compact
        title="Incident Management & Root Cause Evidence"
        subtitle="Deduplicated incident lifecycle. Root causes are heuristic inferences labeled Probable — Unconfirmed."
        actions={
          hasFilters ? (
            <Button variant="ghost" size="xs" onClick={clearFilters}>
              Clear filters
            </Button>
          ) : undefined
        }
      >
        {/* Filter toolbar */}
        <div className="flex flex-wrap items-center gap-2 mb-4">
          <div className="relative flex-1 min-w-[200px]">
            <Search
              className="h-3.5 w-3.5 text-text-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search tower, incident, or cause..."
              aria-label="Search incidents"
              className="w-full rounded-md border border-border-subtle bg-surface-elevated pl-8 pr-3 py-1.5 text-xs text-text-primary placeholder:text-text-muted"
            />
          </div>

          <select
            aria-label="Filter by lifecycle status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}
            className="rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-text-primary cursor-pointer"
          >
            <option value="all">All statuses</option>
            <option value="active">Active (fault ongoing)</option>
            <option value="recovered">Recovered (cooldown)</option>
            <option value="resolved">Resolved (cleared)</option>
          </select>

          <select
            aria-label="Filter by severity"
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-text-primary cursor-pointer"
          >
            <option value="">All severities</option>
            <option value="critical">Critical (P1)</option>
            <option value="high">High (P2)</option>
            <option value="medium">Medium (P3)</option>
            <option value="low">Low (P4)</option>
          </select>

          <select
            aria-label="Filter by probable root cause"
            value={causeFilter}
            onChange={(e) => setCauseFilter(e.target.value)}
            className="rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-text-primary cursor-pointer"
          >
            <option value="">All causes</option>
            {Object.entries(CAUSE_LABELS).map(([k, lbl]) => (
              <option key={k} value={k}>
                {lbl}
              </option>
            ))}
          </select>

          <label className="inline-flex items-center gap-1.5 text-xs text-text-secondary cursor-pointer px-1">
            <input
              type="checkbox"
              checked={allRuns}
              onChange={(e) => setAllRuns(e.target.checked)}
              className="accent-[#e52632] cursor-pointer"
            />
            Include prior runs
          </label>
        </div>

        {incQuery.isLoading && <LoadingState label="Loading incidents..." />}
        {incQuery.isError && (
          <ErrorState
            message={
              incQuery.error instanceof Error
                ? incQuery.error.message
                : 'Failed to load incidents'
            }
            onRetry={() => void incQuery.refetch()}
          />
        )}
        {!incQuery.isLoading && !incQuery.isError && filtered.length === 0 && (
          <EmptyState
            title="No matching incidents"
            description="Inject a failure scenario on the Overview page or adjust filters to inspect historical incidents."
          />
        )}

        {filtered.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-border-subtle text-[10px] uppercase tracking-[0.06em] text-text-muted">
                  <th className="py-2 pr-3 font-medium">Incident</th>
                  <th className="py-2 pr-3 font-medium">Tower(s)</th>
                  <th className="py-2 pr-3 font-medium">Lifecycle</th>
                  <th className="py-2 pr-3 font-medium">Severity</th>
                  <th className="py-2 pr-3 font-medium">Probable Cause</th>
                  <th className="py-2 pr-3 font-medium">Detection</th>
                  <th className="py-2 pr-3 font-medium text-right">Current / Peak Impact</th>
                  <th className="py-2 font-medium text-right">Window (Obs.)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle/60">
                {filtered.map((inc) => {
                  const sevMeta = SEVERITY_META[inc.severity]
                  const stMeta = STATUS_DISPLAY[inc.status]
                  const StIcon = stMeta.icon
                  const isSel = selected?.incident_id === inc.incident_id
                  const scorePct = Math.max(0, Math.min(100, inc.severity_score))
                  return (
                    <tr
                      key={`${inc.run_id}-${inc.incident_id}`}
                      tabIndex={0}
                      onClick={() => setSelectedId(inc.incident_id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          setSelectedId(inc.incident_id)
                        }
                      }}
                      className={`cursor-pointer transition-colors ${
                        isSel
                          ? 'bg-accent-soft/65 shadow-[inset_3px_0_0_#e52632]'
                          : 'hover:bg-surface-elevated/80'
                      }`}
                    >
                      <td className="py-2.5 pr-3 pl-2 font-mono font-semibold text-text-primary whitespace-nowrap">
                        {inc.incident_id}
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-text-secondary whitespace-nowrap">
                        {inc.tower_ids.join(', ')}
                      </td>
                      <td className="py-2.5 pr-3 whitespace-nowrap">
                        <Badge className={stMeta.className} title={stMeta.detail}>
                          <StIcon className="h-3 w-3 shrink-0" aria-hidden="true" />
                          {stMeta.label}
                        </Badge>
                      </td>
                      <td className="py-2.5 pr-3 whitespace-nowrap">
                        <div className="flex items-center gap-2">
                          <Badge className={sevMeta.className}>
                            {sevMeta.label} ({inc.priority})
                          </Badge>
                          <div
                            className="hidden sm:block w-12 h-1.5 rounded-full bg-surface-elevated overflow-hidden"
                            title={`Severity score ${inc.severity_score.toFixed(1)}/100`}
                          >
                            <div
                              className={`h-full rounded-full ${
                                inc.severity === 'critical'
                                  ? 'bg-red-500'
                                  : inc.severity === 'high'
                                    ? 'bg-orange-500'
                                    : inc.severity === 'medium'
                                      ? 'bg-amber-400'
                                      : 'bg-cyan-400'
                              }`}
                              style={{ width: `${scorePct}%` }}
                            />
                          </div>
                        </div>
                      </td>
                      <td className="py-2.5 pr-3 text-text-primary whitespace-nowrap">
                        {CAUSE_LABELS[inc.probable_cause] ?? inc.probable_cause}
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-[11px] text-text-secondary whitespace-nowrap">
                        {inc.detection_method}
                      </td>
                      <td className="py-2.5 pr-3 font-mono tabular-nums text-right text-text-primary whitespace-nowrap">
                        {formatNum(inc.affected_customers)}{' '}
                        <span className="text-text-muted">
                          / {formatNum(inc.peak_affected_customers)}
                        </span>
                      </td>
                      <td className="py-2.5 font-mono tabular-nums text-right text-text-muted whitespace-nowrap">
                        T{inc.first_seen_tick}–T{inc.last_seen_tick} ({inc.occurrence_count})
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {/* Incident detail drawer */}
      {selected && (
        <>
          <div
            aria-hidden="true"
            onClick={() => setSelectedId(null)}
            className="fixed inset-0 z-30 bg-black/45 sm:hidden"
          />
          <aside
            aria-label={`Incident ${selected.incident_id} detail`}
            className="fixed inset-y-0 right-0 z-40 w-full max-w-lg bg-surface border-l border-border-strong flex flex-col noc-drawer-shadow"
          >
            <header className="px-4 py-3 border-b border-border-subtle bg-surface-overlay/50 flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <h2 className="font-mono text-base font-semibold text-text-primary">
                    {selected.incident_id}
                  </h2>
                  <Badge className={STATUS_DISPLAY[selected.status].className}>
                    {STATUS_DISPLAY[selected.status].label}
                  </Badge>
                  <Badge className="bg-amber-500/15 text-amber-200 border-amber-500/40 text-[10px]">
                    Probable — Unconfirmed
                  </Badge>
                </div>
                <p className="text-xs text-text-secondary mt-1 font-mono truncate">
                  {selected.tower_ids.join(', ')} • Run {selected.run_id}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedId(null)}
                aria-label="Close incident detail drawer"
                className="p-1.5 rounded-md border border-border-subtle bg-surface-elevated text-text-secondary hover:text-text-primary cursor-pointer shrink-0"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </header>

            <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
              {/* Root cause & rule-match heuristic bar */}
              <section className="rounded-lg border border-border-subtle bg-surface-elevated p-3 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[10px] font-semibold uppercase tracking-[0.06em] text-text-muted">
                    Primary Probable Root Cause
                  </span>
                  <span className="font-mono text-[11px] font-semibold text-text-primary">
                    {selected.diagnosis.evidence_strength.toFixed(2)} / 1.00
                  </span>
                </div>
                <div className="text-sm font-semibold text-text-primary">
                  {CAUSE_LABELS[selected.probable_cause] ?? selected.probable_cause}
                </div>
                <div className="h-1.5 w-full rounded-full bg-canvas overflow-hidden">
                  <div
                    className="h-full rounded-full bg-amber-400"
                    style={{
                      width: `${Math.max(0, Math.min(100, selected.diagnosis.evidence_strength * 100))}%`,
                    }}
                  />
                </div>
                <div className="text-[10px] text-text-muted">
                  Heuristic rule-match strength — not a calibrated AI probability.
                </div>
                {selected.diagnosis.alternative_causes.length > 0 && (
                  <div className="pt-1 text-[11px] text-text-secondary border-t border-border-subtle">
                    Alternatives:{' '}
                    {selected.diagnosis.alternative_causes
                      .map(([c, s]) => `${CAUSE_LABELS[c] ?? c} (${s.toFixed(2)})`)
                      .join(', ')}
                  </div>
                )}
                <p className="text-[10px] text-text-muted leading-relaxed">
                  {selected.diagnosis.caveat}
                </p>
              </section>

              {/* Customer impact breakdown */}
              <section className="space-y-1.5">
                <h3 className="text-[10px] font-semibold uppercase tracking-[0.06em] text-text-muted">
                  Customer Impact Breakdown
                </h3>
                <div className="grid grid-cols-3 gap-2 font-mono tabular-nums">
                  <div className="rounded-md border border-border-subtle bg-surface-elevated p-2.5">
                    <div className="text-[10px] text-text-muted font-sans">Disconnected</div>
                    <div className="text-sm text-status-outage font-semibold mt-0.5">
                      {formatNum(selected.disconnected_customers)}
                    </div>
                  </div>
                  <div className="rounded-md border border-border-subtle bg-surface-elevated p-2.5">
                    <div className="text-[10px] text-text-muted font-sans">Est. Degraded</div>
                    <div className="text-sm text-status-degraded font-semibold mt-0.5">
                      {formatNum(selected.degraded_customers)}
                    </div>
                  </div>
                  <div className="rounded-md border border-border-subtle bg-surface-elevated p-2.5">
                    <div className="text-[10px] text-text-muted font-sans">Affected / Peak</div>
                    <div className="text-sm text-text-primary font-semibold mt-0.5">
                      {formatNum(selected.affected_customers)} /{' '}
                      {formatNum(selected.peak_affected_customers)}
                    </div>
                  </div>
                </div>
              </section>

              {/* Honest Milestone Lifecycle Timeline */}
              <section className="space-y-2">
                <div className="flex items-center gap-1.5">
                  <Clock className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
                  <h3 className="text-[10px] font-semibold uppercase tracking-[0.06em] text-text-muted">
                    Recorded Lifecycle Timeline
                  </h3>
                </div>
                <ol className="relative ml-2 border-l border-border-strong pl-4 space-y-3">
                  {buildIncidentTimeline(selected).map((m) => {
                    const dotClass =
                      m.tone === 'critical'
                        ? 'bg-red-500'
                        : m.tone === 'warning'
                          ? 'bg-amber-400'
                          : m.tone === 'healthy'
                            ? 'bg-emerald-400'
                            : 'bg-cyan-400'
                    return (
                      <li key={m.key} className="relative">
                        <span
                          aria-hidden="true"
                          className={`absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full ring-2 ring-surface ${dotClass}`}
                        />
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-text-primary">{m.title}</span>
                          <span className="font-mono text-[10px] text-text-muted">
                            {m.tickLabel}
                          </span>
                        </div>
                        <p className="text-[11px] text-text-secondary mt-0.5 leading-snug">
                          {m.detail}
                        </p>
                      </li>
                    )
                  })}
                </ol>
              </section>

              {/* Supporting observable evidence */}
              <section className="space-y-1.5">
                <h3 className="text-[10px] font-semibold uppercase tracking-[0.06em] text-text-muted">
                  Supporting Observable Evidence
                </h3>
                <ul className="space-y-1.5">
                  {selected.evidence.map((ev, i) => (
                    <li
                      key={`${ev.metric}-${i}`}
                      className="rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-2 space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[11px] font-semibold text-status-info">
                          {ev.metric}
                        </span>
                        {ev.observed_value !== null && (
                          <span className="font-mono text-[10px] text-text-muted">
                            obs: {String(ev.observed_value)}
                            {ev.threshold !== null ? ` (thr: ${String(ev.threshold)})` : ''}
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] text-text-secondary leading-snug">
                        {ev.message}
                      </p>
                    </li>
                  ))}
                </ul>
              </section>

              {/* Neighbor context */}
              <section className="space-y-1.5">
                <h3 className="text-[10px] font-semibold uppercase tracking-[0.06em] text-text-muted">
                  Neighbor Topology Context
                </h3>
                <p className="rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-2 text-text-secondary leading-relaxed">
                  {selected.diagnosis.neighbor_context.summary}
                </p>
              </section>

              {/* Severity scoring factor bars */}
              <section className="space-y-1.5">
                <h3 className="text-[10px] font-semibold uppercase tracking-[0.06em] text-text-muted">
                  Severity Scoring ({selected.severity_score.toFixed(1)} / 100 → {selected.priority})
                </h3>
                <div className="space-y-1.5">
                  {selected.severity_assessment.factors.map((f) => {
                    const pct = f.max_points > 0 ? Math.min(100, (f.points / f.max_points) * 100) : 0
                    return (
                      <div
                        key={f.name}
                        className="rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-2 space-y-1"
                      >
                        <div className="flex justify-between font-mono text-[11px]">
                          <span className="text-text-primary">{f.name}</span>
                          <span className="text-text-secondary tabular-nums">
                            {f.points.toFixed(1)} / {f.max_points}
                          </span>
                        </div>
                        <div className="h-1 w-full rounded-full bg-canvas overflow-hidden">
                          <div
                            className="h-full rounded-full bg-accent/85"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <div className="text-[10px] text-text-muted">{f.detail}</div>
                      </div>
                    )
                  })}
                </div>
              </section>

              {/* Recommended diagnostic actions */}
              <section className="space-y-1.5">
                <h3 className="text-[10px] font-semibold uppercase tracking-[0.06em] text-text-muted">
                  Recommended Diagnostic Actions
                </h3>
                <ul className="space-y-1">
                  {selected.diagnosis.recommended_actions.map((act, i) => (
                    <li
                      key={i}
                      className="flex items-start gap-2 rounded-md border border-border-subtle bg-surface-elevated/70 px-2.5 py-1.5 text-text-secondary"
                    >
                      <span className="font-mono text-[10px] text-status-info mt-0.5 shrink-0">
                        {i + 1}.
                      </span>
                      <span>{act}</span>
                    </li>
                  ))}
                </ul>
              </section>
            </div>
          </aside>
        </>
      )}
    </div>
  )
}
