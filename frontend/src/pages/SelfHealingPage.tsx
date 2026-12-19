import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { AlertTriangle, CheckCircle2, Pause, Play, Sparkles } from 'lucide-react'
import { ApiError, apiClient } from '../api/client'
import { useRecoveryHistoryQuery } from '../api/queries'
import { useNocStore } from '../store/nocStore'
import type { RecoveryApplyResponse, RecoveryPlan } from '../types/api'
import { formatNum, formatPct, formatRatioPct } from '../utils/format'
import { NetworkTopologyGraph } from '../components/topology/NetworkTopologyGraph'
import { Badge, EmptyState, LoadingState, Panel } from '../components/ui/Primitives'

export function SelfHealingPage() {
  const queryClient = useQueryClient()
  const simStatus = useNocStore((s) => s.simulationStatus)
  const runId = useNocStore((s) => s.runId)
  const stateVersion = useNocStore((s) => s.stateVersion)
  const towers = useNocStore((s) => s.towers)
  const edges = useNocStore((s) => s.edges)
  const activeAllocations = useNocStore((s) => s.activeAllocations)
  const selectedTowerId = useNocStore((s) => s.selectedTowerId)
  const setSelectedTowerId = useNocStore((s) => s.setSelectedTowerId)

  const previewBundle = useNocStore((s) => s.previewBundle)
  const setPreviewBundle = useNocStore((s) => s.setPreviewBundle)
  const selectedStrategy = useNocStore((s) => s.previewStrategy)
  const setSelectedStrategy = useNocStore((s) => s.setPreviewStrategy)

  const [applyBanner, setApplyBanner] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null)
  const [appliedReceipt, setAppliedReceipt] = useState<RecoveryApplyResponse | null>(null)
  const [idempotencyKey, setIdempotencyKey] = useState<string>('')

  const historyQuery = useRecoveryHistoryQuery()

  const pauseMutation = useMutation({
    mutationFn: () => apiClient.controlSimulation({ action: 'pause' }),
    onSuccess: (updated) => {
      useNocStore.setState({ simulationStatus: updated })
    },
  })

  const resumeMutation = useMutation({
    mutationFn: () => apiClient.controlSimulation({ action: 'resume' }),
    onSuccess: (updated) => {
      useNocStore.setState({ simulationStatus: updated })
    },
  })

  const previewMutation = useMutation({
    mutationFn: () => apiClient.previewRecovery(true),
    onSuccess: (bundle) => {
      setPreviewBundle(bundle)
      setAppliedReceipt(null)
      setApplyBanner(null)
      setIdempotencyKey(`ui-${bundle.state_version}-${Date.now()}`)
    },
    onError: (err: Error) => {
      setApplyBanner({ kind: 'err', text: `Preview failed: ${err.message}` })
    },
  })

  const applyMutation = useMutation({
    mutationFn: (plan: RecoveryPlan) =>
      apiClient.applyRecovery({
        plan_id: plan.plan_id,
        strategy: plan.strategy,
        idempotency_key: idempotencyKey || plan.plan_id,
      }),
    onSuccess: (res) => {
      setAppliedReceipt(res)
      setApplyBanner({
        kind: 'ok',
        text: res.idempotent_replay
          ? `Idempotent replay confirmed for ${res.receipt.plan_id}.`
          : `Verified live apply: ${formatNum(res.receipt.reallocated_users)} users reallocated (state v${res.receipt.applied_state_version}). Remaining unserved: ${formatNum(res.receipt.remaining_unserved_users)}.`,
      })
      void queryClient.invalidateQueries({ queryKey: ['recovery-history'] })
      void queryClient.invalidateQueries({ queryKey: ['topology'] })
      void queryClient.invalidateQueries({ queryKey: ['incidents'] })
    },
    onError: (err: Error) => {
      if (err instanceof ApiError && err.status === 409) {
        setApplyBanner({
          kind: 'err',
          text: `${err.message} Click "Generate Preview" to review a fresh plan for the current state.`,
        })
      } else {
        setApplyBanner({ kind: 'err', text: err.message })
      }
    },
  })

  const isPaused = !(simStatus?.is_running ?? false)
  const activePlan =
    previewBundle && (selectedStrategy === 'optimized' ? previewBundle.optimized : previewBundle.greedy)
  const isStale =
    previewBundle !== null &&
    (previewBundle.run_id !== runId || previewBundle.state_version !== stateVersion)

  const compareChartData = previewBundle
    ? [
        {
          metric: 'Unserved Users',
          Before: previewBundle.optimized.before_metrics.total_unserved_customers,
          'Optimized (MILP)': previewBundle.optimized.after_metrics.total_unserved_customers,
          Greedy: previewBundle.greedy.after_metrics.total_unserved_customers,
        },
        {
          metric: 'Est. Degraded',
          Before: previewBundle.optimized.before_metrics.estimated_degraded_customers,
          'Optimized (MILP)': previewBundle.optimized.after_metrics.estimated_degraded_customers,
          Greedy: previewBundle.greedy.after_metrics.estimated_degraded_customers,
        },
      ]
    : []

  return (
    <div className="space-y-4">
      {/* Guided workflow stepper */}
      <Panel
        title="Self-Healing Recovery Workflow (HiGHS MILP vs Greedy)"
        subtitle="Non-mutating preview stamped with run_id and state_version. Modeled allocation cost reflects congestion/distance penalty — not monetary savings."
      >
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => pauseMutation.mutate()}
            disabled={isPaused || pauseMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded border border-border-subtle bg-surface-elevated hover:border-border-strong disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-text-primary"
          >
            <Pause className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
            1. {isPaused ? 'Paused' : 'Pause Simulation'}
          </button>

          <button
            type="button"
            onClick={() => previewMutation.mutate()}
            disabled={previewMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded bg-accent hover:bg-accent-hover disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-white"
          >
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            2. {previewMutation.isPending ? 'Solving MILP...' : 'Generate Preview'}
          </button>

          <button
            type="button"
            onClick={() => activePlan && applyMutation.mutate(activePlan)}
            disabled={
              !activePlan ||
              applyMutation.isPending ||
              activePlan.transfers.length === 0 ||
              isStale ||
              Boolean(appliedReceipt && appliedReceipt.receipt.plan_id === activePlan.plan_id)
            }
            className="inline-flex items-center gap-1.5 rounded border border-emerald-500/50 bg-emerald-500/15 hover:bg-emerald-500/25 disabled:opacity-40 px-3 py-1.5 text-xs font-medium text-emerald-300"
          >
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            3. {applyMutation.isPending ? 'Applying...' : `Apply ${selectedStrategy === 'optimized' ? 'Optimized' : 'Greedy'}`}
          </button>

          <button
            type="button"
            onClick={() => resumeMutation.mutate()}
            disabled={!isPaused || resumeMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded border border-border-subtle bg-surface-elevated hover:border-border-strong disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-text-primary"
          >
            <Play className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
            4. Resume Simulation
          </button>
        </div>

        {previewBundle && (
          <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px] font-mono text-text-secondary">
            <span>Preview run: {previewBundle.run_id}</span>
            <span>•</span>
            <span>Preview state v{previewBundle.state_version} (live v{stateVersion})</span>
            {isStale && (
              <Badge className="bg-amber-500/15 text-amber-300 border-amber-500/40">
                <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                Stale preview — regenerate before applying
              </Badge>
            )}
          </div>
        )}

        {applyBanner && (
          <div
            role={applyBanner.kind === 'err' ? 'alert' : 'status'}
            className={`mt-3 rounded border px-3 py-2 text-xs ${
              applyBanner.kind === 'err'
                ? 'border-red-500/40 bg-red-500/10 text-red-300'
                : 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
            }`}
          >
            {applyBanner.text}
          </div>
        )}
      </Panel>

      {/* Side-by-side strategy comparison */}
      {previewBundle && activePlan && (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {([previewBundle.optimized, previewBundle.greedy] as const).map((plan) => {
              const isSelected = plan.strategy === selectedStrategy
              return (
                <div
                  key={plan.plan_id}
                  onClick={() => setSelectedStrategy(plan.strategy)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') setSelectedStrategy(plan.strategy)
                  }}
                  className={`rounded-lg border p-4 cursor-pointer transition-colors space-y-3 ${
                    isSelected
                      ? 'border-accent bg-surface ring-1 ring-accent/40'
                      : 'border-border-subtle bg-surface hover:border-border-strong'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div>
                      <h3 className="text-sm font-semibold text-text-primary">
                        {plan.strategy === 'optimized'
                          ? 'Optimized (HiGHS MILP)'
                          : 'Greedy Baseline'}
                      </h3>
                      <p className="text-[11px] font-mono text-text-muted mt-0.5">
                        {plan.plan_id} • {plan.solver_status} ({plan.solver_runtime_ms.toFixed(2)} ms)
                      </p>
                    </div>
                    <Badge
                      className={
                        appliedReceipt?.receipt.plan_id === plan.plan_id
                          ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                          : 'bg-sky-500/15 text-sky-300 border-sky-500/35'
                      }
                    >
                      {appliedReceipt?.receipt.plan_id === plan.plan_id ? 'Applied (Live)' : 'Projected Preview'}
                    </Badge>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
                    <MiniMetric label="Unserved (B → A)" value={`${plan.before_metrics.total_unserved_customers} → ${plan.after_metrics.total_unserved_customers}`} />
                    <MiniMetric label="Restored Unserved" value={formatNum(plan.total_restored_unserved_users)} />
                    <MiniMetric label="Cust. Avail (After)" value={formatPct(plan.after_metrics.customer_service_availability_pct, 1)} />
                    <MiniMetric label="Tower Avail (After)" value={formatPct(plan.after_metrics.tower_availability_pct, 1)} />
                    <MiniMetric label="Health (B → A)" value={`${plan.before_metrics.network_health_score.toFixed(1)} → ${plan.after_metrics.network_health_score.toFixed(1)}`} />
                    <MiniMetric label="Modeled Alloc. Cost" value={plan.total_transfer_cost.toFixed(1)} />
                    <MiniMetric label="Peak Recv Util" value={formatRatioPct(plan.after_metrics.peak_receiver_utilization, 1)} />
                    <MiniMetric label="Affected (After)" value={formatNum(plan.after_metrics.estimated_affected_customers)} />
                    <MiniMetric label="Violations" value={String(plan.constraint_check.recovery_induced_violations)} />
                  </div>

                  {plan.infeasible_sources.length > 0 && (
                    <div className="rounded border border-amber-500/40 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-200">
                      Partial recovery only: {formatNum(plan.remaining_unserved_users)} residual unserved demand on{' '}
                      <span className="font-mono">{plan.infeasible_sources.join(', ')}</span> (insufficient safe neighbor capacity).
                    </div>
                  )}
                </div>
              )
            })}
          </div>

          <p className="text-xs text-text-secondary px-1">
            Comparison summary: <span className="font-medium text-text-primary">{previewBundle.comparison.outcome_summary}</span>
            {' '}• A failed tower remains offline even when all its customers are reassigned to healthy neighbors.
          </p>

          {/* Visual comparison + transfer map */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Panel title="Projected Impact Comparison" subtitle="Before vs Optimized vs Greedy (same synthetic noise)">
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={compareChartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                    <XAxis dataKey="metric" stroke="#64748b" fontSize={11} />
                    <YAxis stroke="#64748b" fontSize={11} width={48} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0f1623', borderColor: '#324461', fontSize: 12 }}
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="Before" fill="#ef4444" isAnimationActive={false} />
                    <Bar dataKey="Optimized (MILP)" fill="#10b981" isAnimationActive={false} />
                    <Bar dataKey="Greedy" fill="#38bdf8" isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Panel>

            <Panel
              title={`Transfer Table (${selectedStrategy === 'optimized' ? 'Optimized MILP' : 'Greedy'})`}
              subtitle={`${activePlan.transfers.length} single-hop edges • total ${formatNum(activePlan.total_reallocated_users)} users`}
            >
              {activePlan.transfers.length === 0 ? (
                <EmptyState
                  title="No transfers proposed"
                  description="Either the network needs no recovery or no eligible operational neighbor has safe headroom below 85%."
                />
              ) : (
                <div className="overflow-x-auto max-h-64 overflow-y-auto">
                  <table className="w-full text-left border-collapse text-xs font-mono">
                    <thead>
                      <tr className="border-b border-border-subtle text-[10px] uppercase text-text-muted font-sans">
                        <th className="py-1.5 pr-2">Source</th>
                        <th className="py-1.5 pr-2">Target</th>
                        <th className="py-1.5 pr-2 text-right">Users</th>
                        <th className="py-1.5 pr-2 text-right">Dist</th>
                        <th className="py-1.5 text-right">Proj. Util</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle/60 tabular-nums">
                      {activePlan.transfers.map((tr, i) => (
                        <tr key={`${tr.source_tower_id}-${tr.target_tower_id}-${i}`}>
                          <td className="py-1.5 pr-2 text-text-primary">{tr.source_tower_id}</td>
                          <td className="py-1.5 pr-2 text-emerald-300">{tr.target_tower_id}</td>
                          <td className="py-1.5 pr-2 text-right">{tr.users}</td>
                          <td className="py-1.5 pr-2 text-right text-text-secondary">{tr.distance_km.toFixed(2)} km</td>
                          <td className="py-1.5 text-right text-text-secondary">{formatRatioPct(tr.projected_receiver_util, 1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>
          </div>

          {towers.length > 0 && (
            <Panel
              title="Projected Recovery Transfer Overlay"
              subtitle="Green dashed edges show proposed single-hop transfers before application."
            >
              <NetworkTopologyGraph
                towers={towers}
                edges={edges}
                selectedTowerId={selectedTowerId}
                onSelectTower={setSelectedTowerId}
                activeAllocations={activeAllocations}
                previewTransfers={activePlan.transfers}
                heightClass="h-[380px]"
              />
            </Panel>
          )}
        </>
      )}

      {/* Persisted Recovery Audit History */}
      <Panel
        title="Persisted Recovery Audit History"
        subtitle="SQLite-persisted applied recovery plans across restarts"
      >
        {historyQuery.isLoading && <LoadingState label="Loading recovery history..." />}
        {!historyQuery.isLoading && (historyQuery.data?.items.length ?? 0) === 0 && (
          <EmptyState
            title="No applied recovery events yet"
            description="Generate a preview above and apply a valid recovery plan to record an audit event."
          />
        )}
        {(historyQuery.data?.items.length ?? 0) > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-border-subtle text-[11px] uppercase tracking-wider text-text-muted">
                  <th className="py-2 pr-3 font-medium">Plan ID</th>
                  <th className="py-2 pr-3 font-medium">Run</th>
                  <th className="py-2 pr-3 font-medium">Strategy</th>
                  <th className="py-2 pr-3 font-medium text-right">Reallocated</th>
                  <th className="py-2 pr-3 font-medium text-right">Rem. Unserved</th>
                  <th className="py-2 pr-3 font-medium text-right">Modeled Cost</th>
                  <th className="py-2 font-medium text-right">State</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle/60 font-mono tabular-nums">
                {historyQuery.data?.items.map((ev) => (
                  <tr key={ev.id}>
                    <td className="py-2 pr-3 text-text-primary">{ev.plan_id}</td>
                    <td className="py-2 pr-3 text-text-muted">{ev.run_id}</td>
                    <td className="py-2 pr-3 text-text-secondary font-sans">{ev.strategy}</td>
                    <td className="py-2 pr-3 text-right text-emerald-300">{ev.reallocated_users}</td>
                    <td className="py-2 pr-3 text-right">{ev.remaining_unserved_users}</td>
                    <td className="py-2 pr-3 text-right text-text-secondary">{ev.total_transfer_cost.toFixed(1)}</td>
                    <td className="py-2 text-right text-text-muted">v{ev.based_on_state_version} → v{ev.applied_state_version}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  )
}

function MiniMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded border border-border-subtle bg-surface-elevated px-2.5 py-1.5">
      <div className="text-[10px] text-text-muted">{label}</div>
      <div className="font-mono font-medium tabular-nums text-text-primary mt-0.5">{value}</div>
    </div>
  )
}
