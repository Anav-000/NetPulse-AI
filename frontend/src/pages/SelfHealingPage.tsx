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
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Pause,
  Play,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { ApiError, apiClient } from '../api/client'
import { useRecoveryHistoryQuery } from '../api/queries'
import { useNocStore } from '../store/nocStore'
import type { RecoveryApplyResponse, RecoveryPlan, TransferEdge } from '../types/api'
import {
  NOC_TOOLTIP_STYLE,
  formatNum,
  formatPct,
  formatRatioPct,
  formatSimTime,
} from '../utils/format'
import { NetworkTopologyGraph } from '../components/topology/NetworkTopologyGraph'
import { Badge, Button, EmptyState, KpiCard, LoadingState, Panel } from '../components/ui/Primitives'

const EMPTY_TRANSFERS: TransferEdge[] = []

export function SelfHealingPage() {
  const queryClient = useQueryClient()
  const simStatus = useNocStore((s) => s.simulationStatus)
  const summary = useNocStore((s) => s.summary)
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
    previewBundle &&
    (selectedStrategy === 'optimized' ? previewBundle.optimized : previewBundle.greedy)

  const isAppliedCurrent = Boolean(
    appliedReceipt && activePlan && appliedReceipt.receipt.plan_id === activePlan.plan_id,
  )
  const isStale =
    previewBundle !== null &&
    (previewBundle.run_id !== runId || previewBundle.state_version !== stateVersion)
  // Fix post-apply contradiction WITHOUT weakening validation: suppress the amber stale badge
  // ONLY when the currently displayed plan matches the verified applied receipt.
  const showStaleWarning = isStale && !isAppliedCurrent

  const applyDisabled =
    !activePlan ||
    applyMutation.isPending ||
    activePlan.transfers.length === 0 ||
    isStale ||
    isAppliedCurrent

  const impactChartData = previewBundle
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

  const costAndUtilData = previewBundle
    ? [
        {
          strategy: 'Optimized (MILP)',
          cost: Number(previewBundle.optimized.total_transfer_cost.toFixed(1)),
          restored: previewBundle.optimized.total_restored_unserved_users,
          peakUtilPct: Number(
            (previewBundle.optimized.after_metrics.peak_receiver_utilization * 100).toFixed(1),
          ),
          runtimeMs: Number(previewBundle.optimized.solver_runtime_ms.toFixed(2)),
        },
        {
          strategy: 'Greedy Baseline',
          cost: Number(previewBundle.greedy.total_transfer_cost.toFixed(1)),
          restored: previewBundle.greedy.total_restored_unserved_users,
          peakUtilPct: Number(
            (previewBundle.greedy.after_metrics.peak_receiver_utilization * 100).toFixed(1),
          ),
          runtimeMs: Number(previewBundle.greedy.solver_runtime_ms.toFixed(2)),
        },
      ]
    : []

  const step1Done = isPaused
  const step2Done = previewBundle !== null && !showStaleWarning
  const step3Done = isAppliedCurrent
  const step4Active = isAppliedCurrent && isPaused

  return (
    <div className="space-y-4">
      {/* Guided 4-step workflow stepper */}
      <Panel
        compact
        title="Self-Healing Recovery Workflow (HiGHS MILP vs Greedy)"
        subtitle="Non-mutating snapshot preview stamped with run_id and state_version. Modeled allocation cost reflects congestion/distance penalty — not financial savings."
      >
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-2.5">
          {/* Step 1: Pause */}
          <StepCard
            step={1}
            title={isPaused ? 'Simulation Paused' : 'Pause Simulation'}
            subtitle="Lock state_version for safe review"
            state={step1Done ? 'done' : 'active'}
          >
            <Button
              variant={step1Done ? 'secondary' : 'primary'}
              size="xs"
              onClick={() => pauseMutation.mutate()}
              disabled={isPaused || pauseMutation.isPending}
              className="w-full"
            >
              <Pause className="h-3.5 w-3.5 text-amber-300" aria-hidden="true" />
              1. {isPaused ? 'Paused' : 'Pause Simulation'}
            </Button>
          </StepCard>

          {/* Step 2: Generate Preview */}
          <StepCard
            step={2}
            title="Generate Preview"
            subtitle="Solve MILP & Greedy without mutating"
            state={step2Done ? 'done' : step1Done ? 'active' : 'pending'}
          >
            <Button
              variant={step2Done ? 'secondary' : 'primary'}
              size="xs"
              onClick={() => previewMutation.mutate()}
              disabled={previewMutation.isPending}
              className="w-full"
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              2. {previewMutation.isPending ? 'Solving MILP...' : 'Generate Preview'}
            </Button>
          </StepCard>

          {/* Step 3: Apply */}
          <StepCard
            step={3}
            title={isAppliedCurrent ? 'Applied Live' : `Apply ${selectedStrategy === 'optimized' ? 'Optimized' : 'Greedy'}`}
            subtitle="Atomic, idempotent transfer execution"
            state={step3Done ? 'done' : step2Done && !applyDisabled ? 'active' : 'pending'}
          >
            <Button
              variant={step3Done ? 'success' : 'success'}
              size="xs"
              onClick={() => activePlan && applyMutation.mutate(activePlan)}
              disabled={applyDisabled}
              className="w-full"
            >
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              3.{' '}
              {applyMutation.isPending
                ? 'Applying...'
                : isAppliedCurrent
                  ? 'Applied'
                  : `Apply ${selectedStrategy === 'optimized' ? 'Optimized' : 'Greedy'}`}
            </Button>
          </StepCard>

          {/* Step 4: Resume */}
          <StepCard
            step={4}
            title="Resume Simulation"
            subtitle="Allocations persist across live ticks"
            state={step4Active ? 'active' : !isPaused && isAppliedCurrent ? 'done' : 'pending'}
          >
            <Button
              variant={step4Active ? 'primary' : 'secondary'}
              size="xs"
              onClick={() => resumeMutation.mutate()}
              disabled={!isPaused || resumeMutation.isPending}
              className="w-full"
            >
              <Play className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
              4. Resume Simulation
            </Button>
          </StepCard>
        </div>

        {/* Version/state metadata bar */}
        {previewBundle && (
          <div className="mt-3 pt-2.5 border-t border-border-subtle flex flex-wrap items-center gap-2 text-[11px] font-mono text-text-secondary">
            <span>Run: {previewBundle.run_id}</span>
            <span className="text-text-muted">•</span>
            <span>
              Preview v{previewBundle.state_version} (live v{stateVersion})
            </span>

            {isAppliedCurrent && appliedReceipt && (
              <Badge className="bg-emerald-500/15 text-emerald-200 border-emerald-500/40 font-sans">
                <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                Applied — live state updated (v{appliedReceipt.receipt.based_on_state_version} → v
                {appliedReceipt.receipt.applied_state_version})
              </Badge>
            )}

            {showStaleWarning && (
              <Badge className="bg-amber-500/15 text-amber-200 border-amber-500/40 font-sans">
                <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                Stale preview — regenerate before applying
              </Badge>
            )}
          </div>
        )}

        {applyBanner && (
          <div
            role={applyBanner.kind === 'err' ? 'alert' : 'status'}
            className={`mt-3 rounded-md border px-3 py-2 text-xs ${
              applyBanner.kind === 'err'
                ? 'border-red-500/40 bg-red-500/10 text-red-200'
                : 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200'
            }`}
          >
            {applyBanner.text}
          </div>
        )}
      </Panel>

      {/* Meaningful empty state before a preview has been generated */}
      {!previewBundle && (
        <Panel compact title="Current Recovery Readiness" subtitle="Snapshot summary prior to generating an optimization preview">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 mb-3">
            <KpiCard
              label="Unserved Demand"
              value={summary ? formatNum(summary.total_unserved_customers) : '—'}
              tone={summary && summary.total_unserved_customers > 0 ? 'critical' : 'healthy'}
              sublabel="Eligible outage/overflow"
            />
            <KpiCard
              label="Offline Towers"
              value={summary ? String(summary.offline_towers) : '—'}
              tone={summary && summary.offline_towers > 0 ? 'warning' : 'healthy'}
              sublabel={summary ? `of ${summary.total_towers} total` : undefined}
            />
            <KpiCard
              label="Active Offloads"
              value={String(activeAllocations.length)}
              tone={activeAllocations.length > 0 ? 'info' : 'default'}
              sublabel="Persistent cyan paths"
            />
            <KpiCard
              label="Sim State"
              value={isPaused ? 'Paused' : 'Running'}
              tone={isPaused ? 'warning' : 'healthy'}
              sublabel={`Version v${stateVersion >= 0 ? stateVersion : 0}`}
            />
          </div>
          <p className="text-xs text-text-secondary leading-relaxed">
            Follow steps <span className="font-mono text-text-primary">1 → 4</span> above to compute
            exact single-hop HiGHS MILP and deterministic Greedy recovery plans on a cloned snapshot
            without mutating live telemetry. If a tower outage is active on the Overview page,
            projected restoration metrics and exact transfer edges appear here for inspection before
            atomic application.
          </p>
        </Panel>
      )}

      {/* Side-by-side strategy comparison & before/after metrics */}
      {previewBundle && activePlan && (
        <>
          {/* Before -> After KPI Strip for selected strategy */}
          <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-2.5">
            <KpiCard
              label="Unserved (B → A)"
              value={`${formatNum(activePlan.before_metrics.total_unserved_customers)} → ${formatNum(activePlan.after_metrics.total_unserved_customers)}`}
              sublabel={`${formatNum(activePlan.total_restored_unserved_users)} restored`}
              tone={activePlan.remaining_unserved_users > 0 ? 'warning' : 'healthy'}
            />
            <KpiCard
              label="Customer Avail."
              value={formatPct(activePlan.after_metrics.customer_service_availability_pct, 1)}
              sublabel={`was ${formatPct(activePlan.before_metrics.customer_service_availability_pct, 1)}`}
              tone={activePlan.remaining_unserved_users > 0 ? 'warning' : 'healthy'}
            />
            <KpiCard
              label="Tower Avail."
              value={formatPct(activePlan.after_metrics.tower_availability_pct, 1)}
              sublabel="Failed sites stay offline"
              tone={activePlan.after_metrics.tower_availability_pct < 100 ? 'warning' : 'healthy'}
            />
            <KpiCard
              label="Network Health"
              value={`${activePlan.before_metrics.network_health_score.toFixed(1)} → ${activePlan.after_metrics.network_health_score.toFixed(1)}`}
              sublabel={isAppliedCurrent ? 'Verified live delta' : 'Projected delta'}
              tone="healthy"
            />
            <KpiCard
              label="Peak Recv Util"
              value={formatRatioPct(activePlan.after_metrics.peak_receiver_utilization, 1)}
              sublabel="85.0% hard safe ceiling"
              tone={activePlan.after_metrics.peak_receiver_utilization > 0.85 ? 'critical' : 'info'}
            />
            <KpiCard
              label="Modeled Cost"
              value={formatNum(activePlan.total_transfer_cost, 1)}
              sublabel="Penalty (not $ savings)"
              tone="default"
            />
          </div>

          {/* Strategy selector cards */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {([previewBundle.optimized, previewBundle.greedy] as const).map((plan) => {
              const isSelected = plan.strategy === selectedStrategy
              const isThisApplied = appliedReceipt?.receipt.plan_id === plan.plan_id
              return (
                <div
                  key={plan.plan_id}
                  onClick={() => setSelectedStrategy(plan.strategy)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      setSelectedStrategy(plan.strategy)
                    }
                  }}
                  className={`noc-card rounded-lg p-4 cursor-pointer transition-colors space-y-3 ${
                    isSelected
                      ? 'border-accent ring-1 ring-accent/40'
                      : 'hover:border-border-strong'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2 flex-wrap">
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="text-sm font-semibold text-text-primary">
                          {plan.strategy === 'optimized'
                            ? 'Optimized (HiGHS MILP)'
                            : 'Greedy Baseline'}
                        </h3>
                        {isSelected && (
                          <Badge className="bg-accent-soft text-red-200 border-accent/40 text-[10px]">
                            Selected
                          </Badge>
                        )}
                      </div>
                      <p className="text-[11px] font-mono text-text-muted mt-0.5">
                        {plan.plan_id} • {plan.solver_status} • {plan.solver_runtime_ms.toFixed(2)} ms
                      </p>
                    </div>
                    <Badge
                      className={
                        isThisApplied
                          ? 'bg-emerald-500/15 text-emerald-200 border-emerald-500/40'
                          : 'bg-cyan-500/12 text-cyan-200 border-cyan-500/35'
                      }
                    >
                      {isThisApplied ? 'Verified Live Apply' : 'Projected Preview'}
                    </Badge>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
                    <MiniMetric
                      label="Restored Unserved"
                      value={formatNum(plan.total_restored_unserved_users)}
                    />
                    <MiniMetric
                      label="Residual Unserved"
                      value={formatNum(plan.remaining_unserved_users)}
                      accent={plan.remaining_unserved_users > 0 ? 'text-status-outage' : 'text-status-healthy'}
                    />
                    <MiniMetric
                      label="Modeled Cost"
                      value={formatNum(plan.total_transfer_cost, 1)}
                    />
                    <MiniMetric
                      label="Peak Recv Util"
                      value={formatRatioPct(plan.after_metrics.peak_receiver_utilization, 1)}
                    />
                    <MiniMetric
                      label="Exec Time"
                      value={`${plan.solver_runtime_ms.toFixed(2)} ms`}
                    />
                    <MiniMetric
                      label="Cap Violations"
                      value={String(plan.constraint_check.recovery_induced_violations)}
                      accent={
                        plan.constraint_check.recovery_induced_violations > 0
                          ? 'text-status-outage'
                          : 'text-status-healthy'
                      }
                    />
                  </div>

                  {plan.infeasible_sources.length > 0 && (
                    <div className="rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200 flex items-start gap-2">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5 text-amber-400" aria-hidden="true" />
                      <span>
                        Partial recovery only: <span className="font-mono font-semibold">{formatNum(plan.remaining_unserved_users)}</span>{' '}
                        unserved demand remains on{' '}
                        <span className="font-mono">{plan.infeasible_sources.join(', ')}</span>{' '}
                        due to insufficient safe neighbor headroom (&le;85%).
                      </span>
                    </div>
                  )}
                </div>
              )
            })}
          </div>

          <p className="text-xs text-text-secondary px-1 flex items-center gap-1.5 flex-wrap">
            <ArrowRight className="h-3.5 w-3.5 text-status-info shrink-0" aria-hidden="true" />
            <span>Comparison:</span>
            <span className="font-medium text-text-primary">
              {previewBundle.comparison.outcome_summary}
            </span>
            <span className="text-text-muted">
              • Modeled allocation cost is a synthetic congestion/distance penalty, not financial savings.
            </span>
          </p>

          {/* Dual comparison charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Panel
              compact
              title="Unserved & Degraded Users (Before vs After)"
              subtitle="Identical snapshot and synthetic noise across both strategies"
            >
              <div className="h-60 w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={impactChartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#1d2a3f" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="metric" stroke="#70829a" fontSize={11} tickLine={false} />
                    <YAxis stroke="#70829a" fontSize={10} tickLine={false} axisLine={false} width={48} />
                    <Tooltip contentStyle={NOC_TOOLTIP_STYLE} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="Before" fill="#ef4444" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    <Bar dataKey="Optimized (MILP)" fill="#10b981" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    <Bar dataKey="Greedy" fill="#22d3ee" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Panel>

            <Panel
              compact
              title="Modeled Cost & Peak Utilization (MILP vs Greedy)"
              subtitle="Highlights trade-offs even when both strategies tie on restored users (non-financial)"
            >
              <div className="h-60 w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={costAndUtilData} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
                    <CartesianGrid stroke="#1d2a3f" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="strategy" stroke="#70829a" fontSize={11} tickLine={false} />
                    <YAxis
                      yAxisId="cost"
                      stroke="#a3b1c6"
                      fontSize={10}
                      tickLine={false}
                      axisLine={false}
                      width={52}
                    />
                    <YAxis
                      yAxisId="util"
                      orientation="right"
                      domain={[0, 100]}
                      stroke="#f59e0b"
                      fontSize={10}
                      tickLine={false}
                      axisLine={false}
                      width={40}
                      unit="%"
                    />
                    <Tooltip contentStyle={NOC_TOOLTIP_STYLE} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar
                      yAxisId="cost"
                      dataKey="cost"
                      name="Modeled Cost"
                      fill="#10b981"
                      radius={[3, 3, 0, 0]}
                      isAnimationActive={false}
                    />
                    <Bar
                      yAxisId="util"
                      dataKey="peakUtilPct"
                      name="Peak Recv Util (%)"
                      fill="#f59e0b"
                      radius={[3, 3, 0, 0]}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Panel>
          </div>

          {/* Transfer Table */}
          <Panel
            compact
            title={`Transfer Table (${selectedStrategy === 'optimized' ? 'Optimized MILP' : 'Greedy'})`}
            subtitle={`${activePlan.transfers.length} single-hop edges • ${formatNum(activePlan.total_reallocated_users)} total users moved`}
          >
            {activePlan.transfers.length === 0 ? (
              <EmptyState
                title="No transfers proposed"
                description="Either the network needs no recovery or no eligible operational neighbor has safe headroom below 85%."
              />
            ) : (
              <div className="overflow-x-auto max-h-72 overflow-y-auto">
                <table className="w-full text-left border-collapse text-xs font-mono">
                  <thead>
                    <tr className="border-b border-border-subtle text-[10px] uppercase text-text-muted font-sans tracking-[0.06em]">
                      <th className="py-2 pr-3 font-medium">Source</th>
                      <th className="py-2 pr-3 font-medium">Target</th>
                      <th className="py-2 pr-3 font-medium">Purpose</th>
                      <th className="py-2 pr-3 font-medium text-right">Users</th>
                      <th className="py-2 pr-3 font-medium text-right">Distance</th>
                      <th className="py-2 font-medium text-right">Proj. Recv Util</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle/60 tabular-nums">
                    {activePlan.transfers.map((tr, i) => {
                      const utilPct = Math.min(100, tr.projected_receiver_util * 100)
                      return (
                        <tr key={`${tr.source_tower_id}-${tr.target_tower_id}-${i}`}>
                          <td className="py-2 pr-3 text-text-primary">{tr.source_tower_id}</td>
                          <td className="py-2 pr-3 text-emerald-300">{tr.target_tower_id}</td>
                          <td className="py-2 pr-3 font-sans">
                            <Badge className="text-[10px] bg-surface-elevated text-text-secondary border-border-subtle">
                              {tr.purpose === 'unserved_restoration' ? 'Restoration' : 'Proactive'}
                            </Badge>
                          </td>
                          <td className="py-2 pr-3 text-right font-semibold text-text-primary">
                            {formatNum(tr.users)}
                          </td>
                          <td className="py-2 pr-3 text-right text-text-secondary">
                            {tr.distance_km.toFixed(2)} km
                          </td>
                          <td className="py-2 text-right">
                            <div className="inline-flex items-center gap-2 justify-end">
                              <div className="relative w-16 h-1.5 rounded-full bg-canvas overflow-hidden">
                                <div
                                  className="h-full rounded-full bg-emerald-400"
                                  style={{ width: `${utilPct}%` }}
                                />
                                <span
                                  className="absolute top-0 bottom-0 w-px bg-slate-200/70"
                                  style={{ left: '85%' }}
                                />
                              </div>
                              <span className="text-text-secondary w-11">
                                {formatRatioPct(tr.projected_receiver_util, 1)}
                              </span>
                            </div>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          {towers.length > 0 && (
            <Panel
              compact
              title="Recovery Transfer Topology Overlay"
              subtitle="Emerald dotted lines show projected preview transfers; cyan long-dash lines show live applied offloads."
            >
              <NetworkTopologyGraph
                towers={towers}
                edges={edges}
                selectedTowerId={selectedTowerId}
                onSelectTower={setSelectedTowerId}
                activeAllocations={activeAllocations}
                previewTransfers={isAppliedCurrent ? EMPTY_TRANSFERS : activePlan.transfers}
                heightClass="h-[400px]"
              />
            </Panel>
          )}
        </>
      )}

      {/* Persisted Recovery Audit History */}
      <Panel
        compact
        title="Persisted Recovery Audit History"
        subtitle="SQLite-persisted applied recovery events retained across container restarts"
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
                <tr className="border-b border-border-subtle text-[10px] uppercase tracking-[0.06em] text-text-muted">
                  <th className="py-2 pr-3 font-medium">Plan ID</th>
                  <th className="py-2 pr-3 font-medium">Strategy</th>
                  <th className="py-2 pr-3 font-medium text-right">Reallocated</th>
                  <th className="py-2 pr-3 font-medium text-right">Rem. Unserved</th>
                  <th className="py-2 pr-3 font-medium text-right">Modeled Cost</th>
                  <th className="py-2 pr-3 font-medium text-right">State</th>
                  <th className="py-2 font-medium text-right">Applied At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle/60 font-mono tabular-nums">
                {historyQuery.data?.items.map((ev) => (
                  <tr key={ev.id} className="hover:bg-surface-elevated/60">
                    <td className="py-2 pr-3 text-text-primary whitespace-nowrap">
                      {ev.plan_id}
                    </td>
                    <td className="py-2 pr-3 font-sans whitespace-nowrap">
                      <Badge
                        className={
                          ev.strategy === 'optimized'
                            ? 'bg-emerald-500/12 text-emerald-200 border-emerald-500/35 text-[10px]'
                            : 'bg-cyan-500/12 text-cyan-200 border-cyan-500/35 text-[10px]'
                        }
                      >
                        {ev.strategy}
                      </Badge>
                    </td>
                    <td className="py-2 pr-3 text-right text-emerald-300 font-semibold">
                      {formatNum(ev.reallocated_users)}
                    </td>
                    <td className="py-2 pr-3 text-right text-text-secondary">
                      {formatNum(ev.remaining_unserved_users)}
                    </td>
                    <td className="py-2 pr-3 text-right text-text-secondary">
                      {formatNum(ev.total_transfer_cost, 1)}
                    </td>
                    <td className="py-2 pr-3 text-right text-text-muted whitespace-nowrap">
                      v{ev.based_on_state_version} → v{ev.applied_state_version}
                    </td>
                    <td className="py-2 text-right text-text-muted text-[11px] whitespace-nowrap">
                      {formatSimTime(ev.created_at)}
                    </td>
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

function StepCard({
  step,
  title,
  subtitle,
  state,
  children,
}: {
  step: number
  title: string
  subtitle: string
  state: 'done' | 'active' | 'pending'
  children: React.ReactNode
}) {
  const ringClass =
    state === 'done'
      ? 'border-emerald-500/45 bg-emerald-500/5'
      : state === 'active'
        ? 'border-accent/60 bg-accent-soft/40'
        : 'border-border-subtle bg-surface-elevated/60'
  const numClass =
    state === 'done'
      ? 'bg-emerald-500 text-slate-950'
      : state === 'active'
        ? 'bg-accent text-white'
        : 'bg-border-strong text-text-secondary'

  return (
    <div className={`rounded-lg border p-3 flex flex-col justify-between gap-2.5 ${ringClass}`}>
      <div className="flex items-start gap-2.5">
        <span
          className={`h-5 w-5 rounded-full text-[11px] font-mono font-bold flex items-center justify-center shrink-0 mt-0.5 ${numClass}`}
        >
          {state === 'done' ? '✓' : step}
        </span>
        <div className="min-w-0">
          <div className="text-xs font-semibold text-text-primary leading-tight">{title}</div>
          <div className="text-[10px] text-text-muted leading-snug mt-0.5">{subtitle}</div>
        </div>
      </div>
      {children}
    </div>
  )
}

function MiniMetric({
  label,
  value,
  accent,
}: {
  label: string
  value: string
  accent?: string
}) {
  return (
    <div className="rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-1.5">
      <div className="text-[10px] text-text-muted">{label}</div>
      <div className={`font-mono font-semibold tabular-nums mt-0.5 ${accent ?? 'text-text-primary'}`}>
        {value}
      </div>
    </div>
  )
}
