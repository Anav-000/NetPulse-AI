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
import { useBenchmarkReportQuery, useMlEvaluationQuery } from '../api/queries'
import { SCENARIO_LABELS, formatPct } from '../utils/format'
import { Badge, EmptyState, ErrorState, KpiCard, LoadingState, Panel } from '../components/ui/Primitives'

export function BenchmarksPage() {
  const mlQuery = useMlEvaluationQuery()
  const benchQuery = useBenchmarkReportQuery()

  const ml = mlQuery.data?.report
  const actMl = ml?.test_evaluation.active_towers_only.isolation_forest
  const actBl = ml?.test_evaluation.active_towers_only.threshold_baseline
  const hybMl = ml?.test_evaluation.end_to_end.isolation_forest_hybrid
  const hybBl = ml?.test_evaluation.end_to_end.threshold_baseline

  const scenarioRecallData = ml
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
    : []

  const bench = benchQuery.data
  const seed42Results = bench ? bench.results.filter((r) => r.seed === 42) : []

  return (
    <div className="space-y-4">
      {/* Section A: ML Anomaly Detection */}
      <Panel
        title="ML Anomaly Detection Evaluation (Synthetic Episodes)"
        subtitle="Held-out seeds 301–305 untouched during training (101–106) and calibration (201–203). Not real-world carrier accuracy."
      >
        {mlQuery.isLoading && <LoadingState label="Loading ML evaluation report..." />}
        {mlQuery.isError && (
          <ErrorState
            title="ML evaluation artifact unavailable"
            message={mlQuery.error instanceof Error ? mlQuery.error.message : 'Unable to load evaluation report'}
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
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
              <KpiCard label="Active IF F1" value={actMl.f1_score.toFixed(4)} sublabel={`vs Baseline ${actBl.f1_score.toFixed(4)}`} tone="healthy" />
              <KpiCard label="Active IF ROC-AUC" value={actMl.roc_auc?.toFixed(4) ?? 'N/A'} sublabel={`vs Baseline ${actBl.roc_auc?.toFixed(4) ?? 'N/A'}`} />
              <KpiCard label="Active IF PR-AUC" value={actMl.pr_auc?.toFixed(4) ?? 'N/A'} sublabel={`Baseline higher: ${actBl.pr_auc?.toFixed(4) ?? 'N/A'}`} tone="warning" />
              <KpiCard label="Normal FPR" value={formatPct(actMl.false_positive_rate * 100, 2)} sublabel={`Baseline ${formatPct(actBl.false_positive_rate * 100, 2)}`} />
            </div>

            {/* Active vs Hybrid comparison table */}
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[11px] uppercase tracking-wider text-text-muted">
                    <th className="py-2 pr-3 font-medium">Evaluation Scope / Model</th>
                    <th className="py-2 pr-3 font-medium text-right">Accuracy</th>
                    <th className="py-2 pr-3 font-medium text-right">Precision</th>
                    <th className="py-2 pr-3 font-medium text-right">Recall</th>
                    <th className="py-2 pr-3 font-medium text-right">F1</th>
                    <th className="py-2 pr-3 font-medium text-right">FPR</th>
                    <th className="py-2 pr-3 font-medium text-right">ROC-AUC</th>
                    <th className="py-2 font-medium text-right">PR-AUC</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60 font-mono tabular-nums">
                  <tr>
                    <td className="py-2 pr-3 font-sans text-text-primary">Hybrid IF (incl. Heartbeat)</td>
                    <td className="py-2 pr-3 text-right">{hybMl.accuracy.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{hybMl.precision.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{hybMl.recall.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right text-emerald-300">{hybMl.f1_score.toFixed(4)}</td>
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
                  <tr>
                    <td className="py-2 pr-3 font-sans text-text-primary">Active-Only Isolation Forest</td>
                    <td className="py-2 pr-3 text-right">{actMl.accuracy.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actMl.precision.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actMl.recall.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right text-emerald-300">{actMl.f1_score.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actMl.false_positive_rate.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right text-emerald-300">{actMl.roc_auc?.toFixed(4)}</td>
                    <td className="py-2 text-right">{actMl.pr_auc?.toFixed(4)}</td>
                  </tr>
                  <tr>
                    <td className="py-2 pr-3 font-sans text-text-secondary">Active-Only Threshold Baseline</td>
                    <td className="py-2 pr-3 text-right">{actBl.accuracy.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actBl.precision.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actBl.recall.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actBl.f1_score.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actBl.false_positive_rate.toFixed(4)}</td>
                    <td className="py-2 pr-3 text-right">{actBl.roc_auc?.toFixed(4)}</td>
                    <td className="py-2 text-right text-amber-300">{actBl.pr_auc?.toFixed(4)}</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <p className="text-xs text-text-secondary bg-surface-elevated border border-border-subtle rounded px-3 py-2">
              Honest note: Isolation Forest leads on F1, Precision, FPR, and ROC-AUC, while the static threshold baseline achieves higher <span className="text-amber-300 font-medium">PR-AUC ({actBl.pr_auc?.toFixed(4)} vs {actMl.pr_auc?.toFixed(4)})</span>, slightly higher recall on <span className="font-mono">signal_interference</span>, and faster inference ({actBl.inference_ms_per_1k_rows?.toFixed(3)} vs {actMl.inference_ms_per_1k_rows?.toFixed(3)} ms / 1k rows).
            </p>

            {/* Confusion matrices + scenario recall chart */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="space-y-3">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-text-muted">
                  Active-Tower Confusion Matrices
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <ConfusionMatrixCard title="Isolation Forest" tn={actMl.tn} fp={actMl.fp} fn={actMl.fn} tp={actMl.tp} />
                  <ConfusionMatrixCard title="Threshold Baseline" tn={actBl.tn} fp={actBl.fp} fn={actBl.fn} tp={actBl.tp} />
                </div>
                <div className="text-[11px] text-text-muted font-mono space-y-1 pt-1">
                  <div>Fit time: {ml.model.training_time_ms.toFixed(1)} ms • Threshold: {ml.model.calibration.threshold.toFixed(6)}</div>
                  <div>Train seeds: [{ml.splits.train?.seeds.join(', ')}] ({ml.splits.train?.total_samples.toLocaleString()} normal rows)</div>
                  <div>Val seeds: [{ml.splits.validation?.seeds.join(', ')}] • Test seeds: [{ml.splits.test?.seeds.join(', ')}]</div>
                </div>
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-text-muted mb-2">
                  Per-Scenario Held-Out Recall (%)
                </h3>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={scenarioRecallData} margin={{ top: 4, right: 12, left: 28, bottom: 28 }}>
                      <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                      <XAxis dataKey="scenario" stroke="#64748b" fontSize={10} angle={-18} textAnchor="end" interval={0} height={54} />
                      <YAxis domain={[0, 100]} stroke="#64748b" fontSize={10} unit="%" width={40} />
                      <Tooltip contentStyle={{ backgroundColor: '#0f1623', borderColor: '#324461', fontSize: 12 }} />
                      <Legend wrapperStyle={{ fontSize: 11, paddingTop: 6 }} />
                      <Bar dataKey="IF Hybrid" fill="#10b981" isAnimationActive={false} />
                      <Bar dataKey="Baseline" fill="#38bdf8" isAnimationActive={false} />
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
        title="Self-Healing Recovery Benchmark (12 Scenarios × 3 Seeds)"
        subtitle="HiGHS MILP vs deterministic greedy baseline on identical constraints. Includes ties and infeasible cases."
      >
        {benchQuery.isLoading && <LoadingState label="Loading recovery benchmark report..." />}
        {benchQuery.isError && (
          <ErrorState
            title="Recovery benchmark unavailable"
            message={benchQuery.error instanceof Error ? benchQuery.error.message : 'Unable to load benchmark report'}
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
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
              <KpiCard label="Total Evaluations" value={String(bench.summary.total_evaluations)} sublabel={`Seeds: ${bench.summary.seeds.join(', ')}`} />
              <KpiCard label="Capacity Violations" value={String(bench.summary.total_recovery_violations)} tone="healthy" sublabel="Exact conservation preserved" />
              <KpiCard label="Served Ties / Lower Cost" value={`${bench.summary.ties_on_served} / ${bench.summary.ties_optimized_lower_cost}`} sublabel={`${bench.summary.exact_ties} exact ties`} />
              <KpiCard label="MILP Avg Runtime" value={`${bench.summary.optimized_avg_runtime_ms.toFixed(1)} ms`} sublabel={`Greedy ${bench.summary.greedy_avg_runtime_ms.toFixed(2)} ms`} />
            </div>

            {/* 4-node shared-capacity exhaustive experiment */}
            <div className="rounded-lg border border-border-subtle bg-surface-elevated p-4 space-y-2">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <h3 className="text-sm font-semibold text-text-primary">
                  Shared-Capacity Contention Experiment (Exhaustive-Verified)
                </h3>
                <Badge className="bg-emerald-500/15 text-emerald-300 border-emerald-500/40">
                  Global Optimum Verified
                </Badge>
              </div>
              <p className="text-xs text-text-secondary">
                <span className="font-mono text-text-primary">S1</span> (outage, demand 80 → R_BIG only) competes with{' '}
                <span className="font-mono text-text-primary">S2</span> (outage, demand 120 → R_BIG & R_ALT). Greedy fills R_BIG with S2 first, stranding S1.
              </p>
              <div className="grid grid-cols-3 gap-3 text-center font-mono tabular-nums pt-1">
                <div className="rounded border border-border-subtle bg-surface p-2">
                  <div className="text-[10px] text-text-muted font-sans">Exhaustive Optimum</div>
                  <div className="text-base font-semibold text-text-primary">{bench.toy_shared_capacity_example.exhaustive_optimal_restored} / 200</div>
                </div>
                <div className="rounded border border-emerald-500/40 bg-emerald-500/10 p-2">
                  <div className="text-[10px] text-emerald-300 font-sans">HiGHS MILP</div>
                  <div className="text-base font-semibold text-emerald-300">{bench.toy_shared_capacity_example.optimized_restored} / 200</div>
                </div>
                <div className="rounded border border-amber-500/40 bg-amber-500/10 p-2">
                  <div className="text-[10px] text-amber-300 font-sans">Greedy Baseline</div>
                  <div className="text-base font-semibold text-amber-300">{bench.toy_shared_capacity_example.greedy_restored} / 200 ({bench.toy_shared_capacity_example.greedy_unserved} stranded)</div>
                </div>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-[11px] uppercase tracking-wider text-text-muted">
                    <th className="py-2 pr-3 font-medium">Scenario (Seed 42)</th>
                    <th className="py-2 pr-3 font-medium text-right">Before Unsv.</th>
                    <th className="py-2 pr-3 font-medium text-right">Opt Unsv.</th>
                    <th className="py-2 pr-3 font-medium text-right">Greedy Unsv.</th>
                    <th className="py-2 pr-3 font-medium text-right">Opt Cost</th>
                    <th className="py-2 pr-3 font-medium text-right">Greedy Cost</th>
                    <th className="py-2 font-medium">Measured Outcome</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle/60">
                  {seed42Results.map((r) => (
                    <tr key={r.scenario_key}>
                      <td className="py-2 pr-3 text-text-primary whitespace-nowrap">{r.scenario_name}</td>
                      <td className="py-2 pr-3 font-mono tabular-nums text-right">{r.before_unserved}</td>
                      <td className="py-2 pr-3 font-mono tabular-nums text-right text-emerald-300">{r.optimized.after_unserved}</td>
                      <td className="py-2 pr-3 font-mono tabular-nums text-right">{r.greedy.after_unserved}</td>
                      <td className="py-2 pr-3 font-mono tabular-nums text-right text-emerald-300">{r.optimized.total_cost.toFixed(1)}</td>
                      <td className="py-2 pr-3 font-mono tabular-nums text-right">{r.greedy.total_cost.toFixed(1)}</td>
                      <td className="py-2 text-text-secondary text-[11px]">{r.outcome_summary}</td>
                    </tr>
                  ))}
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
  return (
    <div className="rounded border border-border-subtle bg-surface-elevated p-3 space-y-2">
      <div className="text-xs font-semibold text-text-primary">{title}</div>
      <div className="grid grid-cols-2 gap-1.5 text-center font-mono tabular-nums text-xs">
        <div className="rounded border border-emerald-500/30 bg-emerald-500/10 py-2">
          <div className="text-[10px] text-text-muted font-sans">TN</div>
          <div className="text-emerald-300 font-semibold">{tn.toLocaleString()}</div>
        </div>
        <div className="rounded border border-amber-500/30 bg-amber-500/10 py-2">
          <div className="text-[10px] text-text-muted font-sans">FP</div>
          <div className="text-amber-300 font-semibold">{fp.toLocaleString()}</div>
        </div>
        <div className="rounded border border-red-500/30 bg-red-500/10 py-2">
          <div className="text-[10px] text-text-muted font-sans">FN</div>
          <div className="text-red-300 font-semibold">{fn.toLocaleString()}</div>
        </div>
        <div className="rounded border border-sky-500/30 bg-sky-500/10 py-2">
          <div className="text-[10px] text-text-muted font-sans">TP</div>
          <div className="text-sky-300 font-semibold">{tp.toLocaleString()}</div>
        </div>
      </div>
    </div>
  )
}
