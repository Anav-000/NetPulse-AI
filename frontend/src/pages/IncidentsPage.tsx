import { useMemo, useState } from 'react'
import { Search, ShieldAlert, X } from 'lucide-react'
import { useIncidentsQuery } from '../api/queries'
import { useNocStore } from '../store/nocStore'
import type { IncidentRecord } from '../types/api'
import { CAUSE_LABELS, SEVERITY_META, formatNum } from '../utils/format'
import { Badge, EmptyState, ErrorState, KpiCard, LoadingState, Panel } from '../components/ui/Primitives'

export function IncidentsPage() {
  const summary = useNocStore((s) => s.summary)
  const selectedId = useNocStore((s) => s.selectedIncidentId)
  const setSelectedId = useNocStore((s) => s.setSelectedIncidentId)

  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'recovered' | 'resolved'>('all')
  const [severityFilter, setSeverityFilter] = useState<string>('')
  const [causeFilter, setCauseFilter] = useState<string>('')
  const [search, setSearch] = useState('')
  const [allRuns, setAllRuns] = useState(false)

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
    () => (selectedId ? filtered.find((i) => i.incident_id === selectedId) ?? (incQuery.data?.items ?? []).find((i) => i.incident_id === selectedId) ?? null : null),
    [filtered, incQuery.data?.items, selectedId],
  )

  const sevCounts = summary?.active_incidents_by_severity ?? {}

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <KpiCard
          label="Active Incidents"
          value={String(summary?.active_incident_count ?? 0)}
          tone={(summary?.active_incident_count ?? 0) > 0 ? 'warning' : 'healthy'}
          icon={<ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />}
        />
        <KpiCard label="Critical (P1)" value={String(sevCounts.critical ?? 0)} tone={(sevCounts.critical ?? 0) > 0 ? 'critical' : 'default'} />
        <KpiCard label="High (P2)" value={String(sevCounts.high ?? 0)} tone={(sevCounts.high ?? 0) > 0 ? 'warning' : 'default'} />
        <KpiCard label="Medium (P3)" value={String(sevCounts.medium ?? 0)} />
        <KpiCard label="Low (P4)" value={String(sevCounts.low ?? 0)} />
      </div>

      <Panel
        title="Incident Management & Root Cause Evidence"
        subtitle="Deduplicated incident lifecycle. Root causes are heuristic inferences labeled Probable — Unconfirmed."
      >
        {/* Filter toolbar */}
        <div className="flex flex-wrap items-center gap-2.5 mb-4">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="h-3.5 w-3.5 text-text-muted absolute left-2.5 top-2" aria-hidden="true" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search tower, incident, or cause..."
              aria-label="Search incidents"
              className="w-full rounded border border-border-subtle bg-surface-elevated pl-8 pr-3 py-1.5 text-xs text-text-primary placeholder:text-text-muted focus-visible:outline-2 focus-visible:outline-accent"
            />
          </div>

          <select
            aria-label="Filter by lifecycle status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}
            className="rounded border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-text-primary"
          >
            <option value="all">All statuses</option>
            <option value="active">Active</option>
            <option value="recovered">Recovered (cooldown)</option>
            <option value="resolved">Resolved</option>
          </select>

          <select
            aria-label="Filter by severity"
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="rounded border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-text-primary"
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
            className="rounded border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-text-primary"
          >
            <option value="">All causes</option>
            {Object.entries(CAUSE_LABELS).map(([k, lbl]) => (
              <option key={k} value={k}>
                {lbl}
              </option>
            ))}
          </select>

          <label className="inline-flex items-center gap-1.5 text-xs text-text-secondary cursor-pointer">
            <input
              type="checkbox"
              checked={allRuns}
              onChange={(e) => setAllRuns(e.target.checked)}
              className="accent-[#dc2626]"
            />
            Include prior runs
          </label>
        </div>

        {incQuery.isLoading && <LoadingState label="Loading incidents..." />}
        {incQuery.isError && (
          <ErrorState
            message={incQuery.error instanceof Error ? incQuery.error.message : 'Failed to load incidents'}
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
                <tr className="border-b border-border-subtle text-[11px] uppercase tracking-wider text-text-muted">
                  <th className="py-2 pr-3 font-medium">Incident</th>
                  <th className="py-2 pr-3 font-medium">Tower(s)</th>
                  <th className="py-2 pr-3 font-medium">Status</th>
                  <th className="py-2 pr-3 font-medium">Severity</th>
                  <th className="py-2 pr-3 font-medium">Probable Cause</th>
                  <th className="py-2 pr-3 font-medium">Detection</th>
                  <th className="py-2 pr-3 font-medium text-right">Current / Peak Impact</th>
                  <th className="py-2 font-medium text-right">Ticks</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle/60">
                {filtered.map((inc) => {
                  const sevMeta = SEVERITY_META[inc.severity]
                  const isSel = selected?.incident_id === inc.incident_id
                  return (
                    <tr
                      key={`${inc.run_id}-${inc.incident_id}`}
                      onClick={() => setSelectedId(inc.incident_id)}
                      className={`cursor-pointer transition-colors ${
                        isSel ? 'bg-accent-soft/60' : 'hover:bg-surface-elevated/70'
                      }`}
                    >
                      <td className="py-2.5 pr-3 font-mono font-medium text-text-primary whitespace-nowrap">
                        {inc.incident_id}
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-text-secondary whitespace-nowrap">
                        {inc.tower_ids.join(', ')}
                      </td>
                      <td className="py-2.5 pr-3 whitespace-nowrap">
                        <Badge
                          className={
                            inc.status === 'active'
                              ? 'bg-red-500/15 text-red-300 border-red-500/35'
                              : inc.status === 'recovered'
                                ? 'bg-amber-500/15 text-amber-300 border-amber-500/35'
                                : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35'
                          }
                        >
                          {inc.status}
                        </Badge>
                      </td>
                      <td className="py-2.5 pr-3 whitespace-nowrap">
                        <Badge className={sevMeta.className}>
                          {sevMeta.label} ({inc.priority})
                        </Badge>
                      </td>
                      <td className="py-2.5 pr-3 text-text-primary whitespace-nowrap">
                        {CAUSE_LABELS[inc.probable_cause] ?? inc.probable_cause}
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-[11px] text-text-secondary whitespace-nowrap">
                        {inc.detection_method}
                      </td>
                      <td className="py-2.5 pr-3 font-mono tabular-nums text-right text-text-primary whitespace-nowrap">
                        {formatNum(inc.affected_customers)} / {formatNum(inc.peak_affected_customers)}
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
        <aside
          aria-label={`Incident ${selected.incident_id} detail`}
          className="fixed inset-y-0 right-0 z-40 w-full max-w-lg bg-surface border-l border-border-strong flex flex-col"
        >
          <header className="px-4 py-3 border-b border-border-subtle flex items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="font-mono text-base font-semibold text-text-primary">
                  {selected.incident_id}
                </h2>
                <Badge className="bg-amber-500/15 text-amber-300 border-amber-500/40 text-[10px]">
                  Probable — Unconfirmed
                </Badge>
              </div>
              <p className="text-xs text-text-secondary mt-0.5 font-mono">
                {selected.tower_ids.join(', ')} • Run {selected.run_id}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelectedId(null)}
              aria-label="Close incident detail drawer"
              className="p-1.5 rounded border border-border-subtle text-text-muted hover:text-text-primary"
            >
              <X className="h-4 w-4" />
            </button>
          </header>

          <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
            <section className="rounded border border-border-subtle bg-surface-elevated p-3 space-y-1.5">
              <div className="text-[11px] uppercase tracking-wider text-text-muted">
                Primary Probable Root Cause
              </div>
              <div className="text-sm font-semibold text-text-primary">
                {CAUSE_LABELS[selected.probable_cause] ?? selected.probable_cause}
              </div>
              <div className="text-[11px] text-text-secondary">
                Heuristic evidence strength: <span className="font-mono text-text-primary">{selected.diagnosis.evidence_strength.toFixed(2)}</span> (rule match score, not a calibrated probability)
              </div>
              {selected.diagnosis.alternative_causes.length > 0 && (
                <div className="pt-1 text-[11px] text-text-secondary">
                  Alternative plausible causes:{' '}
                  {selected.diagnosis.alternative_causes
                    .map(([c, s]) => `${CAUSE_LABELS[c] ?? c} (${s.toFixed(2)})`)
                    .join(', ')}
                </div>
              )}
              <p className="text-[10px] text-text-muted pt-1">{selected.diagnosis.caveat}</p>
            </section>

            <section className="space-y-1.5">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                Customer Impact Breakdown
              </h3>
              <div className="grid grid-cols-3 gap-2 font-mono tabular-nums">
                <div className="rounded border border-border-subtle bg-surface-elevated p-2">
                  <div className="text-[10px] text-text-muted font-sans">Disconnected</div>
                  <div className="text-sm text-status-outage font-semibold mt-0.5">
                    {formatNum(selected.disconnected_customers)}
                  </div>
                </div>
                <div className="rounded border border-border-subtle bg-surface-elevated p-2">
                  <div className="text-[10px] text-text-muted font-sans">Est. Degraded</div>
                  <div className="text-sm text-status-degraded font-semibold mt-0.5">
                    {formatNum(selected.degraded_customers)}
                  </div>
                </div>
                <div className="rounded border border-border-subtle bg-surface-elevated p-2">
                  <div className="text-[10px] text-text-muted font-sans">Affected / Peak</div>
                  <div className="text-sm text-text-primary font-semibold mt-0.5">
                    {formatNum(selected.affected_customers)} / {formatNum(selected.peak_affected_customers)}
                  </div>
                </div>
              </div>
            </section>

            <section className="space-y-1.5">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                Supporting Observable Evidence
              </h3>
              <ul className="space-y-1.5">
                {selected.evidence.map((ev, i) => (
                  <li key={`${ev.metric}-${i}`} className="rounded border border-border-subtle bg-surface-elevated px-2.5 py-2 text-text-secondary">
                    <span className="font-mono text-text-primary">{ev.metric}</span>: {ev.message}
                  </li>
                ))}
              </ul>
            </section>

            <section className="space-y-1.5">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                Neighbor Topology Context
              </h3>
              <p className="rounded border border-border-subtle bg-surface-elevated px-2.5 py-2 text-text-secondary">
                {selected.diagnosis.neighbor_context.summary}
              </p>
            </section>

            <section className="space-y-1.5">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                Severity Scoring ({selected.severity_score.toFixed(1)}/100 → {selected.priority})
              </h3>
              <div className="space-y-1">
                {selected.severity_assessment.factors.map((f) => (
                  <div key={f.name} className="rounded border border-border-subtle bg-surface-elevated px-2.5 py-1.5">
                    <div className="flex justify-between font-mono text-[11px]">
                      <span className="text-text-primary">{f.name}</span>
                      <span className="text-text-secondary">
                        {f.points.toFixed(1)} / {f.max_points}
                      </span>
                    </div>
                    <div className="text-[10px] text-text-muted mt-0.5">{f.detail}</div>
                  </div>
                ))}
              </div>
            </section>

            <section className="space-y-1.5">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                Recommended Diagnostic Actions
              </h3>
              <ul className="list-disc pl-4 space-y-1 text-text-secondary">
                {selected.diagnosis.recommended_actions.map((act, i) => (
                  <li key={i}>{act}</li>
                ))}
              </ul>
            </section>

            {selected.cause_history.length > 0 && (
              <section className="space-y-1 pt-2 border-t border-border-subtle text-[11px] text-text-muted">
                Cause history: <span className="font-mono text-text-secondary">{selected.cause_history.join(' → ')}</span>
              </section>
            )}
          </div>
        </aside>
      )}
    </div>
  )
}
