import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Flame, Trash2 } from 'lucide-react'
import { apiClient } from '../../api/client'
import { useScenariosQuery } from '../../api/queries'
import { useNocStore } from '../../store/nocStore'
import type { ActiveScenario, ScenarioType } from '../../types/api'
import { SCENARIO_LABELS } from '../../utils/format'
import { Badge, Panel } from '../ui/Primitives'

const EMPTY_SCENARIOS: ActiveScenario[] = []

export function ScenarioControlBar() {
  const queryClient = useQueryClient()
  const towers = useNocStore((s) => s.towers)
  const activeScenarios = useNocStore((s) => s.simulationStatus?.active_scenarios ?? EMPTY_SCENARIOS)
  const scenariosQuery = useScenariosQuery()

  const [scenarioType, setScenarioType] = useState<ScenarioType>('multi_tower_failure')
  const [targetInput, setTargetInput] = useState('')
  const [severity, setSeverity] = useState(0.95)
  const [duration, setDuration] = useState(12)
  const [feedback, setFeedback] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null)

  const injectMutation = useMutation({
    mutationFn: apiClient.injectScenario,
    onSuccess: (res) => {
      setFeedback({
        kind: 'ok',
        text: `Injected ${SCENARIO_LABELS[scenarioType]} (state v${res.state_version}).`,
      })
      void queryClient.invalidateQueries({ queryKey: ['incidents'] })
      void queryClient.invalidateQueries({ queryKey: ['topology'] })
    },
    onError: (err: Error) => {
      setFeedback({ kind: 'err', text: err.message })
    },
  })

  const clearMutation = useMutation({
    mutationFn: () => apiClient.clearScenarios(),
    onSuccess: (res) => {
      setFeedback({
        kind: 'ok',
        text: `Cleared ${res.removed} active scenario(s).`,
      })
      void queryClient.invalidateQueries({ queryKey: ['incidents'] })
      void queryClient.invalidateQueries({ queryKey: ['topology'] })
    },
    onError: (err: Error) => {
      setFeedback({ kind: 'err', text: err.message })
    },
  })

  const catalog = scenariosQuery.data?.scenarios ?? []
  const selectedMeta = catalog.find((c) => c.scenario_type === scenarioType)

  const handleInject = () => {
    setFeedback(null)
    const parsedTargets = targetInput
      .split(',')
      .map((s) => s.trim().toUpperCase())
      .filter(Boolean)

    injectMutation.mutate({
      scenario_type: scenarioType,
      target_tower_ids: parsedTargets.length > 0 ? parsedTargets : undefined,
      severity,
      duration_ticks: duration,
    })
  }

  return (
    <Panel
      title="Scenario Simulation Controls"
      subtitle="Inject reproducible faults into the synthetic digital twin"
      actions={
        activeScenarios.length > 0 ? (
          <button
            type="button"
            onClick={() => clearMutation.mutate()}
            disabled={clearMutation.isPending}
            className="inline-flex items-center gap-1 rounded border border-border-subtle bg-surface-elevated hover:border-red-500/50 px-2.5 py-1 text-xs text-text-secondary hover:text-red-300"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            Clear All ({activeScenarios.length})
          </button>
        ) : undefined
      }
    >
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-3 items-end">
        <div className="lg:col-span-3 space-y-1">
          <label htmlFor="scenario-select" className="block text-[11px] font-medium text-text-muted">
            Failure Scenario
          </label>
          <select
            id="scenario-select"
            value={scenarioType}
            onChange={(e) => setScenarioType(e.target.value as ScenarioType)}
            className="w-full rounded border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-text-primary focus-visible:outline-2 focus-visible:outline-accent"
          >
            {(catalog.length > 0
              ? catalog.map((c) => c.scenario_type)
              : ([
                  'congestion',
                  'tower_outage',
                  'traffic_spike',
                  'backhaul_degradation',
                  'signal_interference',
                  'multi_tower_failure',
                ] as ScenarioType[])
            ).map((st) => (
              <option key={st} value={st}>
                {SCENARIO_LABELS[st] ?? st}
              </option>
            ))}
          </select>
        </div>

        <div className="lg:col-span-3 space-y-1">
          <label htmlFor="target-towers-input" className="block text-[11px] font-medium text-text-muted">
            Target Towers (optional CSV)
          </label>
          <input
            id="target-towers-input"
            type="text"
            value={targetInput}
            onChange={(e) => setTargetInput(e.target.value)}
            placeholder={selectedMeta ? selectedMeta.default_targets.join(', ') : 'e.g. TWR-001, TWR-002'}
            list="tower-id-options"
            className="w-full rounded border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs font-mono text-text-primary placeholder:text-text-muted focus-visible:outline-2 focus-visible:outline-accent"
          />
          <datalist id="tower-id-options">
            {towers.map((t) => (
              <option key={t.tower_id} value={t.tower_id} />
            ))}
          </datalist>
        </div>

        <div className="lg:col-span-2 space-y-1">
          <label htmlFor="severity-input" className="block text-[11px] font-medium text-text-muted">
            Severity ({severity.toFixed(2)})
          </label>
          <input
            id="severity-input"
            type="range"
            min={0.1}
            max={1.0}
            step={0.05}
            value={severity}
            onChange={(e) => setSeverity(Number(e.target.value))}
            className="w-full accent-[#dc2626]"
          />
        </div>

        <div className="lg:col-span-2 space-y-1">
          <label htmlFor="duration-input" className="block text-[11px] font-medium text-text-muted">
            Duration (ticks)
          </label>
          <input
            id="duration-input"
            type="number"
            min={1}
            max={200}
            value={duration}
            onChange={(e) => setDuration(Number(e.target.value))}
            className="w-full rounded border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs font-mono text-text-primary focus-visible:outline-2 focus-visible:outline-accent"
          />
        </div>

        <div className="lg:col-span-2">
          <button
            type="button"
            onClick={handleInject}
            disabled={injectMutation.isPending}
            className="w-full inline-flex items-center justify-center gap-1.5 rounded bg-accent hover:bg-accent-hover disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-white focus-visible:outline-2 focus-visible:outline-red-400"
          >
            <Flame className="h-3.5 w-3.5" aria-hidden="true" />
            {injectMutation.isPending ? 'Injecting...' : 'Inject Scenario'}
          </button>
        </div>
      </div>

      {feedback && (
        <p
          role={feedback.kind === 'err' ? 'alert' : 'status'}
          className={`mt-2.5 text-xs rounded px-2.5 py-1.5 border ${
            feedback.kind === 'err'
              ? 'border-red-500/40 bg-red-500/10 text-red-300'
              : 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
          }`}
        >
          {feedback.text}
        </p>
      )}

      {activeScenarios.length > 0 && (
        <div className="mt-3 pt-2.5 border-t border-border-subtle flex flex-wrap gap-1.5">
          {activeScenarios.map((sc) => (
            <Badge
              key={sc.scenario_id}
              className="bg-red-500/12 text-red-300 border-red-500/35 font-mono text-[10px]"
            >
              {sc.scenario_type} [{sc.target_tower_ids.join(', ')}] ends T{sc.end_tick}
            </Badge>
          ))}
        </div>
      )}
    </Panel>
  )
}
