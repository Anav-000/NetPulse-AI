import { useEffect } from 'react'
import { AlertTriangle, ChevronRight, X } from 'lucide-react'
import { useTowerDetailQuery } from '../../api/queries'
import {
  CAUSE_LABELS,
  STATUS_META,
  ZONE_COLORS,
  ZONE_LABELS,
  formatNum,
  formatPct,
  formatRatioPct,
  formatUnit,
} from '../../utils/format'
import { Badge, ErrorState, LoadingState } from '../ui/Primitives'
import { Sparkline } from '../ui/Sparkline'

export function TowerDetailDrawer({
  towerId,
  onClose,
  onSelectTower,
}: {
  towerId: string | null
  onClose: () => void
  onSelectTower?: (towerId: string) => void
}) {
  const detailQuery = useTowerDetailQuery(towerId)

  useEffect(() => {
    if (!towerId) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [towerId, onClose])

  if (!towerId) return null

  const data = detailQuery.data
  const tower = data?.tower
  const diag = data?.probable_diagnosis
  const st = tower ? STATUS_META[tower.status] : null
  const isOutage = tower?.status === 'outage'
  const utilPct = tower ? Math.max(0, Math.min(100, tower.utilization * 100)) : 0
  const recentHistory = data?.recent_history ?? []
  const utilSeries = recentHistory.map((h) => Number((h.utilization * 100).toFixed(1)))
  const latSeries = recentHistory.map((h) => h.latency_ms)

  return (
    <>
      {/* Subtle backdrop on narrow screens */}
      <div
        aria-hidden="true"
        onClick={onClose}
        className="fixed inset-0 z-30 bg-black/45 sm:hidden"
      />
      <aside
        aria-label={`Tower ${towerId} details`}
        className="fixed inset-y-0 right-0 z-40 w-full max-w-md bg-surface border-l border-border-strong flex flex-col noc-drawer-shadow"
      >
        <header className="px-4 py-3 border-b border-border-subtle flex items-center justify-between gap-2 bg-surface-overlay/50">
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="font-mono text-base font-semibold text-text-primary">
                {towerId}
              </h2>
              {tower && st && (
                <Badge
                  className="text-[10px]"
                  title={`Operational status: ${st.label}`}
                >
                  <span
                    className="h-1.5 w-1.5 rounded-full"
                    style={{ backgroundColor: st.color }}
                  />
                  {st.label}
                </Badge>
              )}
              {tower?.is_anomaly && (
                <Badge className="bg-amber-500/15 text-amber-200 border-amber-500/40 text-[10px]">
                  Anomaly
                </Badge>
              )}
            </div>
            {tower && (
              <p className="text-xs text-text-secondary mt-0.5 flex items-center gap-1.5">
                <span
                  className="h-1.5 w-1.5 rounded-sm shrink-0"
                  style={{ backgroundColor: ZONE_COLORS[tower.zone] }}
                  aria-hidden="true"
                />
                <span>{tower.name}</span>
                <span className="text-text-muted">•</span>
                <span className="text-text-muted">{ZONE_LABELS[tower.zone]}</span>
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close tower detail drawer"
            className="p-1.5 rounded-md border border-border-subtle bg-surface-elevated text-text-secondary hover:text-text-primary hover:border-border-strong cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </header>

        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {detailQuery.isLoading && <LoadingState label="Loading tower detail..." />}
          {detailQuery.isError && (
            <ErrorState
              message={
                detailQuery.error instanceof Error
                  ? detailQuery.error.message
                  : 'Failed to load tower detail'
              }
              onRetry={() => void detailQuery.refetch()}
            />
          )}

          {tower && data && (
            <>
              {/* Utilization progress bar with 85% safe headroom threshold */}
              <section className="rounded-lg border border-border-subtle bg-surface-elevated p-3 space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-text-secondary">
                    Capacity Utilization
                  </span>
                  <span
                    className={`font-mono font-semibold tabular-nums ${
                      isOutage ? 'text-red-300' : 'text-text-primary'
                    }`}
                  >
                    {isOutage ? 'OFFLINE' : formatRatioPct(tower.utilization, 1)}
                  </span>
                </div>
                <div className="relative h-2.5 w-full rounded-full bg-canvas overflow-hidden border border-border-subtle/70">
                  {!isOutage && (
                    <div
                      className="h-full rounded-full transition-[width] duration-150"
                      style={{
                        width: `${utilPct}%`,
                        backgroundColor: st?.color ?? '#22d3ee',
                      }}
                    />
                  )}
                  <span
                    title="85% safe allocation ceiling"
                    className="absolute top-0 bottom-0 w-0.5 bg-slate-200/75"
                    style={{ left: '85%' }}
                  />
                </div>
                <div className="flex items-center justify-between text-[10px] font-mono text-text-muted">
                  <span>{formatNum(tower.served_users)} served</span>
                  <span>85% safe cap • {formatNum(tower.max_capacity_users)} max</span>
                </div>
              </section>

              {/* Inline recent-history sparklines strictly from real DB samples */}
              {recentHistory.length >= 2 && (
                <section className="grid grid-cols-2 gap-2">
                  <div className="rounded-md border border-border-subtle bg-surface-elevated p-2.5 space-y-1">
                    <div className="flex items-center justify-between text-[10px] text-text-muted">
                      <span>Util Trend</span>
                      <span className="font-mono text-text-secondary">
                        {recentHistory.length} ticks
                      </span>
                    </div>
                    <Sparkline
                      data={utilSeries}
                      color={st?.color ?? '#22d3ee'}
                      fillColor="rgba(34,211,238,0.12)"
                      height={26}
                      width={120}
                      domain={[0, 100]}
                    />
                  </div>
                  <div className="rounded-md border border-border-subtle bg-surface-elevated p-2.5 space-y-1">
                    <div className="flex items-center justify-between text-[10px] text-text-muted">
                      <span>Latency Trend</span>
                      <span className="font-mono text-text-secondary">ms</span>
                    </div>
                    {latSeries.filter((v) => v !== null).length >= 2 ? (
                      <Sparkline
                        data={latSeries}
                        color="#f59e0b"
                        fillColor="rgba(245,158,11,0.12)"
                        height={26}
                        width={120}
                      />
                    ) : (
                      <div className="h-[26px] flex items-center text-[10px] font-mono text-text-muted">
                        N/A (offline)
                      </div>
                    )}
                  </div>
                </section>
              )}

              {/* Exact Customer Accounting */}
              <section className="space-y-2">
                <h3 className="text-[11px] font-semibold uppercase tracking-[0.06em] text-text-muted">
                  Customer Accounting (Exact)
                </h3>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <MetricRow label="Physical Capacity" value={formatNum(tower.max_capacity_users)} />
                  <MetricRow label="Native Demand" value={formatNum(tower.native_offered_demand_users)} />
                  <MetricRow label="Effective Offered" value={formatNum(tower.offered_demand_users)} />
                  <MetricRow
                    label="Served Users"
                    value={formatNum(tower.served_users)}
                    accent="text-status-healthy"
                  />
                  <MetricRow
                    label="Unserved Users"
                    value={formatNum(tower.unserved_users)}
                    accent={tower.unserved_users > 0 ? 'text-status-outage' : undefined}
                  />
                  <MetricRow
                    label="Affected (Est.)"
                    value={formatNum(data.customer_impact.affected_customers)}
                    accent={data.customer_impact.affected_customers > 0 ? 'text-status-degraded' : undefined}
                  />
                  <MetricRow
                    label="Incoming Offload"
                    value={formatNum(tower.incoming_redistributed_users)}
                    accent={tower.incoming_redistributed_users > 0 ? 'text-status-info' : undefined}
                  />
                  <MetricRow
                    label="Outgoing Offload"
                    value={formatNum(tower.outgoing_redistributed_users)}
                    accent={tower.outgoing_redistributed_users > 0 ? 'text-amber-300' : undefined}
                  />
                </div>
              </section>

              {/* RF & Transport KPIs (null rendered strictly as N/A) */}
              <section className="space-y-2 pt-3 border-t border-border-subtle">
                <h3 className="text-[11px] font-semibold uppercase tracking-[0.06em] text-text-muted">
                  Radio & Transport KPIs (Synthetic Estimates)
                </h3>
                {isOutage && (
                  <p className="flex items-start gap-2 text-[11px] text-amber-200 bg-amber-500/10 border border-amber-500/35 rounded-md px-2.5 py-2">
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
                    <span>
                      Tower is offline — active RF/transport telemetry is unavailable and
                      rendered as <span className="font-mono font-semibold">N/A</span>, not zero.
                    </span>
                  </p>
                )}
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <MetricRow
                    label="Latency"
                    value={formatUnit(tower.latency_ms, 'ms', 1)}
                    muted={tower.latency_ms === null}
                  />
                  <MetricRow
                    label="Packet Loss"
                    value={formatPct(tower.packet_loss_pct, 2)}
                    muted={tower.packet_loss_pct === null}
                  />
                  <MetricRow
                    label="RSRP Signal"
                    value={formatUnit(tower.signal_strength_dbm, 'dBm', 1)}
                    muted={tower.signal_strength_dbm === null}
                  />
                  <MetricRow
                    label="Throughput"
                    value={formatUnit(tower.throughput_mbps, 'Mbps', 1)}
                    muted={tower.throughput_mbps === null}
                  />
                  <MetricRow
                    label="Backhaul Util"
                    value={
                      tower.backhaul_utilization === null
                        ? 'N/A'
                        : formatRatioPct(tower.backhaul_utilization)
                    }
                    muted={tower.backhaul_utilization === null}
                  />
                  <MetricRow
                    label="ML Detection"
                    value={tower.is_anomaly ? `${tower.detection_method ?? 'flagged'}` : 'Normal'}
                    accent={tower.is_anomaly ? 'text-status-outage' : 'text-status-healthy'}
                  />
                  {tower.anomaly_score !== null && (
                    <MetricRow
                      label="IF Anomaly Score"
                      value={tower.anomaly_score.toFixed(4)}
                    />
                  )}
                </div>
              </section>

              {/* Probable root cause assessment */}
              {diag && (tower.is_anomaly || tower.status !== 'operational') && (
                <section className="space-y-2 pt-3 border-t border-border-subtle">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <h3 className="text-[11px] font-semibold uppercase tracking-[0.06em] text-text-muted">
                      Root Cause Assessment
                    </h3>
                    <Badge className="bg-amber-500/15 text-amber-200 border-amber-500/40 text-[10px]">
                      Probable — Unconfirmed
                    </Badge>
                  </div>
                  <div className="rounded-md border border-border-subtle bg-surface-elevated p-2.5 space-y-1">
                    <p className="text-sm font-semibold text-text-primary">
                      {CAUSE_LABELS[diag.primary_cause] ?? diag.primary_cause}
                    </p>
                    <p className="text-[11px] text-text-secondary leading-relaxed">
                      {diag.neighbor_context.summary}
                    </p>
                  </div>
                  <ul className="space-y-1.5">
                    {diag.evidence.map((ev, i) => (
                      <li
                        key={`${ev.metric}-${i}`}
                        className="text-[11px] text-text-secondary bg-surface-elevated border border-border-subtle rounded-md px-2.5 py-1.5 leading-snug"
                      >
                        <span className="font-mono text-text-primary">{ev.metric}</span>:{' '}
                        {ev.message}
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              {/* Adjacent neighbors (clickable to inspect directly) */}
              <section className="space-y-2 pt-3 border-t border-border-subtle">
                <h3 className="text-[11px] font-semibold uppercase tracking-[0.06em] text-text-muted">
                  Adjacent Neighbors ({data.neighbor_statuses.length})
                </h3>
                <div className="space-y-1.5">
                  {data.neighbor_statuses.map((nbr) => {
                    const nst = STATUS_META[nbr.status]
                    const inner = (
                      <>
                        <div className="flex items-center gap-2 min-w-0">
                          <span
                            className="h-2 w-2 rounded-full shrink-0"
                            style={{ backgroundColor: nst.color }}
                          />
                          <span className="font-mono font-semibold text-text-primary">
                            {nbr.tower_id}
                          </span>
                          <span className="text-text-muted font-mono text-[10px]">
                            {nbr.distance_km.toFixed(2)} km
                          </span>
                        </div>
                        <div className="flex items-center gap-1.5 font-mono tabular-nums text-[11px] text-text-secondary shrink-0">
                          <span>
                            {nbr.status === 'outage'
                              ? 'OFFLINE'
                              : `${formatRatioPct(nbr.utilization, 0)} • ${formatUnit(nbr.latency_ms, 'ms', 0)}`}
                          </span>
                          {onSelectTower && (
                            <ChevronRight className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
                          )}
                        </div>
                      </>
                    )
                    if (onSelectTower) {
                      return (
                        <button
                          key={nbr.tower_id}
                          type="button"
                          onClick={() => onSelectTower(nbr.tower_id)}
                          className="w-full rounded-md border border-border-subtle bg-surface-elevated hover:border-border-strong px-2.5 py-2 flex items-center justify-between gap-2 text-xs text-left transition-colors cursor-pointer"
                        >
                          {inner}
                        </button>
                      )
                    }
                    return (
                      <div
                        key={nbr.tower_id}
                        className="rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-2 flex items-center justify-between gap-2 text-xs"
                      >
                        {inner}
                      </div>
                    )
                  })}
                </div>
              </section>
            </>
          )}
        </div>
      </aside>
    </>
  )
}

function MetricRow({
  label,
  value,
  accent,
  muted = false,
}: {
  label: string
  value: string
  accent?: string
  muted?: boolean
}) {
  return (
    <div className="rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-1.5">
      <div className="text-[10px] text-text-muted">{label}</div>
      <div
        className={`font-mono font-semibold tabular-nums mt-0.5 ${
          muted ? 'text-text-muted' : accent ?? 'text-text-primary'
        }`}
      >
        {value}
      </div>
    </div>
  )
}
