import { X } from 'lucide-react'
import { useTowerDetailQuery } from '../../api/queries'
import {
  CAUSE_LABELS,
  STATUS_META,
  ZONE_LABELS,
  formatNum,
  formatPct,
  formatRatioPct,
  formatUnit,
} from '../../utils/format'
import { Badge, ErrorState, LoadingState } from '../ui/Primitives'

export function TowerDetailDrawer({
  towerId,
  onClose,
}: {
  towerId: string | null
  onClose: () => void
}) {
  const detailQuery = useTowerDetailQuery(towerId)

  if (!towerId) return null

  const data = detailQuery.data
  const tower = data?.tower
  const diag = data?.probable_diagnosis
  const st = tower ? STATUS_META[tower.status] : null

  return (
    <aside
      aria-label={`Tower ${towerId} details`}
      className="fixed inset-y-0 right-0 z-40 w-full max-w-md bg-surface border-l border-border-strong flex flex-col"
    >
      <header className="px-4 py-3 border-b border-border-subtle flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h2 className="font-mono text-base font-semibold text-text-primary">
              {towerId}
            </h2>
            {tower && st && (
              <Badge
                className="text-[10px]"
              >
                <span
                  className="h-1.5 w-1.5 rounded-full"
                  style={{ backgroundColor: st.color }}
                />
                {st.label}
              </Badge>
            )}
          </div>
          {tower && (
            <p className="text-xs text-text-secondary mt-0.5">
              {tower.name} • {ZONE_LABELS[tower.zone]}
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close tower detail drawer"
          className="p-1.5 rounded border border-border-subtle text-text-muted hover:text-text-primary focus-visible:outline-2 focus-visible:outline-accent"
        >
          <X className="h-4 w-4" />
        </button>
      </header>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {detailQuery.isLoading && <LoadingState label="Loading tower detail..." />}
        {detailQuery.isError && (
          <ErrorState
            message={detailQuery.error instanceof Error ? detailQuery.error.message : 'Failed to load tower detail'}
            onRetry={() => void detailQuery.refetch()}
          />
        )}

        {tower && data && (
          <>
            {/* Customer accounting */}
            <section className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-text-muted">
                Customer Accounting (Exact)
              </h3>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <MetricRow label="Physical Capacity" value={formatNum(tower.max_capacity_users)} />
                <MetricRow label="Utilization" value={tower.status === 'outage' ? 'OFFLINE' : formatRatioPct(tower.utilization)} />
                <MetricRow label="Native Demand" value={formatNum(tower.native_offered_demand_users)} />
                <MetricRow label="Effective Offered" value={formatNum(tower.offered_demand_users)} />
                <MetricRow label="Served Users" value={formatNum(tower.served_users)} accent="text-status-healthy" />
                <MetricRow
                  label="Unserved Users"
                  value={formatNum(tower.unserved_users)}
                  accent={tower.unserved_users > 0 ? 'text-status-outage' : undefined}
                />
                <MetricRow label="Incoming Offload" value={formatNum(tower.incoming_redistributed_users)} />
                <MetricRow label="Outgoing Offload" value={formatNum(tower.outgoing_redistributed_users)} />
              </div>
            </section>

            {/* RF & Transport KPIs (null rendered strictly as N/A) */}
            <section className="space-y-2 pt-3 border-t border-border-subtle">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-text-muted">
                Radio & Transport KPIs (Synthetic Estimates)
              </h3>
              {tower.status === 'outage' && (
                <p className="text-[11px] text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded px-2.5 py-1.5">
                  Tower is offline — active KPIs are unavailable and rendered as N/A (not zero).
                </p>
              )}
              <div className="grid grid-cols-2 gap-2 text-xs">
                <MetricRow label="Latency" value={formatUnit(tower.latency_ms, 'ms', 1)} />
                <MetricRow label="Packet Loss" value={formatPct(tower.packet_loss_pct, 2)} />
                <MetricRow label="RSRP Signal" value={formatUnit(tower.signal_strength_dbm, 'dBm', 1)} />
                <MetricRow label="Throughput" value={formatUnit(tower.throughput_mbps, 'Mbps', 1)} />
                <MetricRow
                  label="Backhaul Util"
                  value={tower.backhaul_utilization === null ? 'N/A' : formatRatioPct(tower.backhaul_utilization)}
                />
                <MetricRow
                  label="ML Detection"
                  value={
                    tower.is_anomaly
                      ? `${tower.detection_method ?? 'flagged'}`
                      : 'Normal'
                  }
                  accent={tower.is_anomaly ? 'text-status-outage' : 'text-status-healthy'}
                />
                {tower.anomaly_score !== null && (
                  <MetricRow label="IF Anomaly Score" value={tower.anomaly_score.toFixed(4)} />
                )}
              </div>
            </section>

            {/* Probable diagnosis (explicitly unconfirmed) */}
            {diag && (tower.is_anomaly || tower.status !== 'operational') && (
              <section className="space-y-2 pt-3 border-t border-border-subtle">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-text-muted">
                    Root Cause Assessment
                  </h3>
                  <Badge className="bg-amber-500/15 text-amber-300 border-amber-500/40 text-[10px]">
                    Probable — Unconfirmed
                  </Badge>
                </div>
                <p className="text-sm font-medium text-text-primary">
                  {CAUSE_LABELS[diag.primary_cause] ?? diag.primary_cause}
                </p>
                <p className="text-[11px] text-text-secondary">{diag.neighbor_context.summary}</p>
                <ul className="space-y-1">
                  {diag.evidence.map((ev, i) => (
                    <li
                      key={`${ev.metric}-${i}`}
                      className="text-[11px] text-text-secondary bg-surface-elevated border border-border-subtle rounded px-2.5 py-1.5"
                    >
                      {ev.message}
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {/* Neighboring towers */}
            <section className="space-y-2 pt-3 border-t border-border-subtle">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-text-muted">
                Adjacent Neighbors ({data.neighbor_statuses.length})
              </h3>
              <div className="space-y-1.5">
                {data.neighbor_statuses.map((nbr) => {
                  const nst = STATUS_META[nbr.status]
                  return (
                    <div
                      key={nbr.tower_id}
                      className="rounded border border-border-subtle bg-surface-elevated px-2.5 py-2 flex items-center justify-between gap-2 text-xs"
                    >
                      <div className="flex items-center gap-2">
                        <span
                          className="h-2 w-2 rounded-full shrink-0"
                          style={{ backgroundColor: nst.color }}
                        />
                        <span className="font-mono font-medium text-text-primary">
                          {nbr.tower_id}
                        </span>
                        <span className="text-text-muted font-mono text-[10px]">
                          {nbr.distance_km.toFixed(2)} km
                        </span>
                      </div>
                      <div className="font-mono tabular-nums text-[11px] text-text-secondary">
                        {nbr.status === 'outage'
                          ? 'OFFLINE'
                          : `${formatRatioPct(nbr.utilization, 0)} • ${formatUnit(nbr.latency_ms, 'ms', 0)}`}
                      </div>
                    </div>
                  )
                })}
              </div>
            </section>
          </>
        )}
      </div>
    </aside>
  )
}

function MetricRow({
  label,
  value,
  accent,
}: {
  label: string
  value: string
  accent?: string
}) {
  return (
    <div className="rounded border border-border-subtle bg-surface-elevated px-2.5 py-1.5">
      <div className="text-[10px] text-text-muted">{label}</div>
      <div className={`font-mono font-medium tabular-nums mt-0.5 ${accent ?? 'text-text-primary'}`}>
        {value}
      </div>
    </div>
  )
}
