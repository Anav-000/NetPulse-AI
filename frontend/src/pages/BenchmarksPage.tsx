import { useMemo, useState } from 'react'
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
import { Info } from 'lucide-react'
import { useBenchmarkReportQuery, useMlEvaluationQuery } from '../api/queries'
import { NOC_TOOLTIP_STYLE, SCENARIO_LABELS, formatPct } from '../utils/format'
import { ContentionDiagram } from '../components/benchmarks/ContentionDiagram'
import {
  Badge,
  EmptyState,
  ErrorState,
  KpiCard,
  LoadingState,
  Panel,
} from '../components/ui/Primitives'

export function BenchmarksPage() {
  const mlQuery = useMlEvaluationQuery()
  const benchQuery = useBenchmarkReportQuery()
  const [selectedSeed, setSelectedSeed] = useState<'all' | number>(42)

  const ml = mlQuery.data?.report
  const actMl = ml?.test_evaluation.active_towers_only.isolation_forest
  const actBl = ml?.test_evaluation.active_towers_only.threshold_baseline
  const hybMl = ml?.test_evaluation.end_to_end.isolation_forest_hybrid
  const hybBl = ml?.test_evaluation.end_to_end.threshold_baseline

  const scenarioRecallData = useMemo(
    () =>
      ml
        ? Object.entries(ml.test_evaluation.per_scenario_recall.isolation_forest_hybrid).map(
            ([k, v]) => ({
              scenario: SCENARIO_LABELS[k] ?? k,
              'IF Hybrid': Number(((v.recall ?? 0) * 100).toFixed(1)),
              Baseline: Number(
                (
                  (ml.test_evaluation.per_scenario_recall.threshold_baseline[k]?.recall ?? 0) *
                  100
                ).toFixed(1),
              ),
            }),
          )
        : [],
    [ml],
  )

  const bench = benchQuery.data
  const availableSeeds = bench?.summary.seeds ?? [42, 77, 123]

  const filteredResults = useMemo(() => {
    if (!bench) return []
    if (selectedSeed === 'all') return bench.results
    return bench.results.filter((r) => r.seed === selectedSeed)
  }, [bench, selectedSeed])

  return (
    <div className="space-y-4">
      {/* Section A: ML Anomaly Detection */}
      <Panel
        compact
        title="ML Anomaly Detection Evaluation (Synthetic Held-Out Episodes)"
        subtitle="Held-out seeds 301–305 untouched during training (101–106) and calibration (201–203). Not real-world carrier accuracy."
      >
        {mlQuery.isLoading && <LoadingState label="Loading ML evaluation report..." />}
        {mlQuery.isError && (
          <ErrorState
            title="ML evaluation artifact unavailable"
            message={
              mlQuery.error instanceof Error
                ? mlQuery.error.message
                : 'Unable to load evaluation report'
            }
            onRetry={() => void mlQuery.refetch()}
          />
        )}
        {!mlQuery.isLoading && !mlQuery.isError && !ml && (
          <EmptyState
            title="No evaluation report found"
            description="Run backend/scripts/run_phase3_ml.py to generate the reproducible ML evaluation artifact."
          />
        )}

        {ml && actMl && actBl && hybMl && hybBl && (
          <div className="space-y-5">
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
              <KpiCard
                label="Active IF F1"
                value={actMl.f1_score.toFixed(4)}
                sublabel={`vs Baseline ${actBl.f1_score.toFixed(4)}`}
                tone="healthy"
              />
              <KpiCard
                label="Active IF ROC-AUC"
                value={actMl.roc_auc?.toFixed(4) ?? 'N/A'}
                sublabel={`vs Baseline ${actBl.roc_auc?.toFixed(4) ?? 'N/A'}`}
                tone="info"
              />
              <KpiCard
                label="Active IF PR-AUC"
                value={actMl.pr_auc?.toFixed(4) ?? 'N/A'}
                sublabel={`Baseline leads: ${actBl.pr_auc?.toFixed(4) ?? 'N/A'}`}
                tone="warning"
              />
              <KpiCard
                label="Normal FPR"
                value={formatPct(actMl.false_positive_rate * 100, 2)}
                sublabel={`Baseline ${formatPct(actBl.false_positive_rate * 100, 2)}`}
              />
            </div>

            {/* Hierarchical evaluation table */}
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[10px] uppercase tracking-[0.06em] text-text-muted">
                    <th className="py-2 pr-3 font-medium">Evaluation Scope / Detector</th>
                    <th className="py-2 pr-3 font-medium text-right">Accuracy</th>
                    <th className="py-2 pr-3 font-medium text-right">Precision</th>
                    <th className="py-2 pr-3 font-medium text-right">Recall</th>
                    <th className="py-2 pr-3 font-medium text-right">F1</th>
                    <th className="py-2 pr-3 font-medium text-right">FPR</th>
                    <th className="py-2 pr-3 font-medium text-right">ROC-AUC*</th>
                    <th className="py-2 font-medium text-right">PR-AUC*</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60 font-mono tabular-nums">
                  <tr className="bg-surface-elevated/35">
                    <td colSpan={8} className="py-1.5 px-1 font-sans text-[10px] font-semibold uppercase tracking-[0.06em] text-status-info">
                      End-to-End Hybrid (Active Telemetry + Deterministic Heartbeat)
                    </td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-3 font-sans text-text-primary">Hybrid Isolation Forest</td>
                    <td className="py-2 pr-3 text-right">{hybMl.accuracy.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{hybMl.precision.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{hybMl.recall.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right text-emerald-300 font-semibold">{hybMl.f1_score.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{hybMl.false_positive_rate.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right text-text-muted">N/A</td>
                    <td className="py-2 text-right text-text-muted">N/A</td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-3 font-sans text-text-secondary">Hybrid Threshold Baseline</td>
                    <td className="py-2 pr-3 text-right">{hybBl.accuracy.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{hybBl.precision.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{hybBl.recall.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{hybBl.f1_score.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{hybBl.false_positive_rate.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right text-text-muted">N/A</td>
                    <td className="py-2 text-right text-text-muted">N/A</td>
                  </tr>
                  <tr className="bg-surface-elevated/35">
                    <td colSpan={8} className="py-1.5 px-1 font-sans text-[10px] font-semibold uppercase tracking-[0.06em] text-status-info">
                      Active Towers Only (Excludes Offline Heartbeat Outages)
                    </td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-3 font-sans text-text-primary">Isolation Forest (ML Only)</td>
                    <td className="py-2 pr-3 text-right">{actMl.accuracy.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actMl.precision.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actMl.recall.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right text-emerald-300 font-semibold">{actMl.f1_score.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actMl.false_positive_rate.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right text-emerald-300 font-semibold">{actMl.roc_auc?.toFixed(4)}</td>
                    <td className="py-2 text-right">{actMl.pr_auc?.toFixed(4)}</td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-3 font-sans text-text-secondary">Static Threshold Baseline</td>
                    <td className="py-2 pr-3 text-right">{actBl.accuracy.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actBl.precision.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actBl.recall.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actBl.f1_score.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actBl.false_positive_rate.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actBl.roc_auc?.toFixed(4)}</td>
                    <td className="py-2 text-right text-amber-300 font-semibold">{actBl.pr_auc?.toFixed(4)}</td>
                  </tr>
                </tbody>
              </table>
            </div>

            {/* Scalar-only ROC/PR honesty note */}
            <div className="flex items-start gap-2 rounded-md border border-border-subtle bg-surface-elevated px-3 py-2 text-[11px] text-text-secondary">
              <Info className="h-3.5 w-3.5 text-status-info shrink-0 mt-0.5" aria-hidden="true" />
              <span>
                <span className="font-medium text-text-primary">*Scalar metrics only:</span>{' '}
                <code className="font-mono text-text-primary">ml_evaluation.json</code> stores
                verified scalar <code className="font-mono">roc_auc</code> and{' '}
                <code className="font-mono">pr_auc</code> values without raw curve coordinate
                arrays, so no synthetic ROC or PR curves are plotted.
              </span>
            </div>

            {/* Honest trade-offs: ML vs Static Threshold */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <div className="rounded-md border border-emerald-500/30 bg-emerald-500/5 p-3 space-y-1.5">
                <div className="font-semibold text-emerald-200">
                  Isolation Forest Strengths & Trade-offs
                </div>
                <ul className="list-disc pl-4 space-y-1 text-[11px] text-text-secondary">
                  <li>Higher F1 (<span className="font-mono text-text-primary">{actMl.f1_score.toFixed(4)}</span> vs {actBl.f1_score.toFixed(4)}), precision, and ROC-AUC (<span className="font-mono text-text-primary">{actMl.roc_auc?.toFixed(4)}</span> vs {actBl.roc_auc?.toFixed(4)}).</li>
                  <li>Lower normal-traffic false-positive rate ({formatPct(actMl.false_positive_rate * 100, 2)} vs {formatPct(actBl.false_positive_rate * 100, 2)}).</li>
                  <li className="text-amber-200/90">Trade-off: lower PR-AUC ({actMl.pr_auc?.toFixed(4)}) and slower inference ({actMl.inference_ms_per_1k_rows?.toFixed(3)} ms / 1k rows).</li>
                </ul>
              </div>
              <div className="rounded-md border border-amber-500/30 bg-amber-500/5 p-3 space-y-1.5">
                <div className="font-semibold text-amber-200">
                  Static Threshold Baseline Strengths & Trade-offs
                </div>
                <ul className="list-disc pl-4 space-y-1 text-[11px] text-text-secondary">
                  <li>Higher <span className="text-amber-200 font-medium">PR-AUC ({actBl.pr_auc?.toFixed(4)} vs {actMl.pr_auc?.toFixed(4)})</span> across active towers.</li>
                  <li>Slightly higher recall on <code className="font-mono text-text-primary">signal_interference</code> and much faster inference ({actBl.inference_ms_per_1k_rows?.toFixed(3)} ms / 1k rows).</li>
                  <li>Trade-off: rigid single-metric thresholds lack multivariate context, raising false positives slightly on normal peaks.</li>
                </ul>
              </div>
            </div>

            {/* Annotated Confusion Matrices + Per-scenario Recall Chart */}
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
              <div className="space-y-3">
                <h3 className="text-[11px] font-semibold uppercase tracking-[0.06em] text-text-muted">
                  Active-Tower Confusion Matrices (Counts & Class %)
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <ConfusionMatrixCard
                    title="Isolation Forest"
                    tn={actMl.tn}
                    fp={actMl.fp}
                    fn={actMl.fn}
                    tp={actMl.tp}
                  />
                  <ConfusionMatrixCard
                    title="Threshold Baseline"
                    tn={actBl.tn}
                    fp={actBl.fp}
                    fn={actBl.fn}
                    tp={actBl.tp}
                  />
                </div>
                <div className="rounded-md border border-border-subtle bg-surface-elevated/60 px-3 py-2 text-[11px] text-text-muted font-mono space-y-1">
                  <div>
                    Fit: {ml.model.training_time_ms.toFixed(1)} ms • Calibrated threshold:{' '}
                    {ml.model.calibration.threshold.toFixed(6)}
                  </div>
                  <div>
                    Train seeds [{ml.splits.train?.seeds.join(', ')}] ({ml.splits.train?.total_samples.toLocaleString()} normal) • Val [{ml.splits.validation?.seeds.join(', ')}] • Test [{ml.splits.test?.seeds.join(', ')}]
                  </div>
                </div>
              </div>

              <div>
                <h3 className="text-[11px] font-semibold uppercase tracking-[0.06em] text-text-muted mb-2">
                  Per-Scenario Held-Out Recall (%)
                </h3>
                <div className="h-64 w-full min-w-0">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={scenarioRecallData}
                      margin={{ top: 6, right: 12, left: 26, bottom: 28 }}
                    >
                      <CartesianGrid stroke="#1d2a3f" strokeDasharray="3 3" vertical={false} />
                      <XAxis
                        dataKey="scenario"
                        stroke="#70829a"
                        fontSize={10}
                        angle={-18}
                        textAnchor="end"
                        interval={0}
                        height={54}
                        tickLine={false}
                      />
                      <YAxis
                        domain={[0, 100]}
                        stroke="#70829a"
                        fontSize={10}
                        unit="%"
                        width={42}
                        tickLine={false}
                        axisLine={false}
                      />
                      <Tooltip contentStyle={NOC_TOOLTIP_STYLE} />
                      <Legend wrapperStyle={{ fontSize: 11, paddingTop: 4 }} />
                      <Bar dataKey="IF Hybrid" fill="#10b981" radius={[2, 2, 0, 0]} isAnimationActive={false} />
                      <Bar dataKey="Baseline" fill="#22d3ee" radius={[2, 2, 0, 0]} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </div>
        )}
      </Panel>

      {/* Section B: Recovery Benchmarking */}
      <Panel
        compact
        title="Self-Healing Recovery Benchmark (12 Scenarios × 3 Seeds)"
        subtitle="HiGHS MILP vs deterministic greedy baseline on identical constraints. Includes exact ties and infeasible cases."
      >
        {benchQuery.isLoading && <LoadingState label="Loading recovery benchmark report..." />}
        {benchQuery.isError && (
          <ErrorState
            title="Recovery benchmark unavailable"
            message={
              benchQuery.error instanceof Error
                ? benchQuery.error.message
                : 'Unable to load benchmark report'
            }
            onRetry={() => void benchQuery.refetch()}
          />
        )}
        {!benchQuery.isLoading && !benchQuery.isError && !bench && (
          <EmptyState
            title="No benchmark report found"
            description="Run backend/scripts/run_phase5_benchmark.py to generate the recovery benchmark artifact."
          />
        )}
        {bench && (
          <div className="space-y-5">
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
              <KpiCard
                label="Total Evaluations"
                value={String(bench.summary.total_evaluations)}
                sublabel={`Seeds: ${availableSeeds.join(', ')}`}
              />
              <KpiCard
                label="Capacity Violations"
                value={String(bench.summary.total_recovery_violations)}
                tone="healthy"
                sublabel="Exact conservation preserved"
              />
              <KpiCard
                label="Served Ties / Lower Cost"
                value={`${bench.summary.ties_on_served} / ${bench.summary.ties_optimized_lower_cost}`}
                sublabel={`${bench.summary.exact_ties} exact ties`}
              />
              <KpiCard
                label="MILP Avg Runtime"
                value={`${bench.summary.optimized_avg_runtime_ms.toFixed(1)} ms`}
                sublabel={`Greedy ${bench.summary.greedy_avg_runtime_ms.toFixed(2)} ms`}
              />
            </div>

            {/* Original 4-node shared-capacity SVG diagram */}
            <ContentionDiagram
              exhaustiveOptimal={bench.toy_shared_capacity_example.exhaustive_optimal_restored}
              milpRestored={bench.toy_shared_capacity_example.optimized_restored}
              greedyRestored={bench.toy_shared_capacity_example.greedy_restored}
              greedyUnserved={bench.toy_shared_capacity_example.greedy_unserved}
            />

            {/* Seed selector toolbar */}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 flex-wrap" role="group" aria-label="Filter benchmark results by seed">
                <span className="text-[11px] text-text-muted mr-1">Seed:</span>
                {availableSeeds.map((seed) => {
                  const active = selectedSeed === seed
                  return (
                    <button
                      key={seed}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setSelectedSeed(seed)}
                      className={`rounded-md border px-2.5 py-1 text-xs font-mono transition-colors cursor-pointer ${
                        active
                          ? 'border-accent bg-accent-soft text-text-primary font-semibold'
                          : 'border-border-subtle bg-surface-elevated text-text-secondary hover:text-text-primary hover:border-border-strong'
                      }`}
                    >
                      Seed {seed}
                    </button>
                  )
                })}
                <button
                  type="button"
                  aria-pressed={selectedSeed === 'all'}
                  onClick={() => setSelectedSeed('all')}
                  className={`rounded-md border px-2.5 py-1 text-xs font-mono transition-colors cursor-pointer ${
                    selectedSeed === 'all'
                      ? 'border-accent bg-accent-soft text-text-primary font-semibold'
                      : 'border-border-subtle bg-surface-elevated text-text-secondary hover:text-text-primary hover:border-border-strong'
                  }`}
                >
                  All ({bench.results.length})
                </button>
              </div>
              <span className="text-[11px] font-mono text-text-muted">
                Showing {filteredResults.length} run{filteredResults.length === 1 ? '' : 's'}
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[10px] uppercase tracking-[0.06em] text-text-muted">
                    <th className="py-2 pr-3 font-medium">Scenario</th>
                    {selectedSeed === 'all' && <th className="py-2 pr-3 font-medium">Seed</th>}
                    <th className="py-2 pr-3 font-medium text-right">Before Unsv.</th>
                    <th className="py-2 pr-3 font-medium text-right">Opt Unsv.</th>
                    <th className="py-2 pr-3 font-medium text-right">Greedy Unsv.</th>
                    <th className="py-2 pr-3 font-medium text-right">Opt Cost</th>
                    <th className="py-2 pr-3 font-medium text-right">Greedy Cost</th>
                    <th className="py-2 font-medium">Measured Outcome</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60">
                  {filteredResults.map((r) => {
                    const costBetter = r.cost_delta_opt_minus_greedy < -0.05
                    const isExactTie =
                      r.served_delta_opt_minus_greedy === 0 && !costBetter
                    return (
                      <tr key={`${r.seed}-${r.scenario_key}`} className="hover:bg-surface-elevated/60">
                        <td className="py-2 pr-3 text-text-primary whitespace-nowrap">
                          {r.scenario_name}
                        </td>
                        {selectedSeed === 'all' && (
                          <td className="py-2 pr-3 font-mono text-text-muted">{r.seed}</td>
                        )}
                        <td className="py-2 pr-3 font-mono tabular-nums text-right">
                          {r.before_unserved}
                        </td>
                        <td className="py-2 pr-3 font-mono tabular-nums text-right text-emerald-300 font-medium">
                          {r.optimized.after_unserved}
                        </td>
                        <td className="py-2 pr-3 font-mono tabular-nums text-right text-text-secondary">
                          {r.greedy.after_unserved}
                        </td>
                        <td
                          className={`py-2 pr-3 font-mono tabular-nums text-right ${
                            costBetter ? 'text-emerald-300 font-medium' : 'text-text-secondary'
                          }`}
                        >
                          {r.optimized.total_cost.toFixed(1)}
                        </td>
                        <td className="py-2 pr-3 font-mono tabular-nums text-right text-text-secondary">
                          {r.greedy.total_cost.toFixed(1)}
                        </td>
                        <td className="py-2 text-text-secondary text-[11px]">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            {costBetter && (
                              <Badge className="bg-emerald-500/12 text-emerald-200 border-emerald-500/35 text-[10px]">
                                Lower cost
                              </Badge>
                            )}
                            {isExactTie && (
                              <Badge className="bg-surface-elevated text-text-muted border-border-subtle text-[10px]">
                                Tie
                              </Badge>
                            )}
                            <span>{r.outcome_summary}</span>
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Panel>
    </div>
  )
}

function ConfusionMatrixCard({
  title,
  tn,
  fp,
  fn,
  tp,
}: {
  title: string
  tn: number
  fp: number
  fn: number
  tp: number
}) {
  const actualNeg = tn + fp
  const actualPos = fn + tp
  const pct = (num: number, denom: number) =>
    denom > 0 ? `${((num / denom) * 100).toFixed(1)}%` : '0.0%'

  return (
    <div className="rounded-lg border border-border-subtle bg-surface-elevated p-3 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <div className="text-xs font-semibold text-text-primary">{title}</div>
        <span className="text-[9px] font-mono uppercase tracking-wider text-text-muted">
          Row % (Recall / TNR)
        </span>
      </div>

      <div className="grid grid-cols-[54px_1fr_1fr] gap-1.5 items-center text-[10px]">
        <div />
        <div className="text-center font-mono uppercase text-text-muted">Pred Norm</div>
        <div className="text-center font-mono uppercase text-text-muted">Pred Anom</div>

        <div className="font-mono uppercase text-text-muted text-right pr-1 leading-tight">
          Actual Norm
        </div>
        <div className="rounded-md border border-emerald-500/35 bg-emerald-500/12 py-2 px-1 text-center font-mono tabular-nums">
          <div className="text-[9px] text-emerald-200/80 font-sans">TN</div>
          <div className="text-emerald-300 font-semibold text-xs">{tn.toLocaleString()}</div>
          <div className="text-[10px] text-emerald-200/80">{pct(tn, actualNeg)}</div>
        </div>
        <div className="rounded-md border border-amber-500/35 bg-amber-500/12 py-2 px-1 text-center font-mono tabular-nums">
          <div className="text-[9px] text-amber-200/80 font-sans">FP</div>
          <div className="text-amber-300 font-semibold text-xs">{fp.toLocaleString()}</div>
          <div className="text-[10px] text-amber-200/80">{pct(fp, actualNeg)}</div>
        </div>

        <div className="font-mono uppercase text-text-muted text-right pr-1 leading-tight">
          Actual Anom
        </div>
        <div className="rounded-md border border-red-500/35 bg-red-500/12 py-2 px-1 text-center font-mono tabular-nums">
          <div className="text-[9px] text-red-200/80 font-sans">FN</div>
          <div className="text-red-300 font-semibold text-xs">{fn.toLocaleString()}</div>
          <div className="text-[10px] text-red-200/80">{pct(fn, actualPos)}</div>
        </div>
        <div className="rounded-md border border-cyan-500/35 bg-cyan-500/12 py-2 px-1 text-center font-mono tabular-nums">
          <div className="text-[9px] text-cyan-200/80 font-sans">TP</div>
          <div className="text-cyan-300 font-semibold text-xs">{tp.toLocaleString()}</div>
          <div className="text-[10px] text-cyan-200/80">{pct(tp, actualPos)}</div>
        </div>
      </div>
    </div>
  )
}
