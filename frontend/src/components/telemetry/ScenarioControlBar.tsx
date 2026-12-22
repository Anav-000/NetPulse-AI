import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Flame, Trash2 } from 'lucide-react'
import { apiClient } from '../../api/client'
import { useScenariosQuery } from '../../api/queries'
import { useNocStore } from '../../store/nocStore'
import type { ActiveScenario, ScenarioType } from '../../types/api'
import { SCENARIO_LABELS } from '../../utils/format'
import { Badge, Button, Panel } from '../ui/Primitives'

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
      compact
      title="Scenario Simulation Controls"
      subtitle="Inject reproducible synthetic faults into the digital twin"
      actions={
        <div className="flex items-center gap-2">
          {activeScenarios.length > 0 && (
            <Badge className="bg-red-500/15 text-red-200 border-red-500/40 font-mono text-[10px]">
              {activeScenarios.length} active
            </Badge>
          )}
          {activeScenarios.length > 0 && (
            <Button
              variant="danger"
              size="xs"
              onClick={() => clearMutation.mutate()}
              disabled={clearMutation.isPending}
            >
              <Trash2 className="h-3 w-3" aria-hidden="true" />
              Clear All
            </Button>
          )}
        </div>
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
            className="w-full rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-text-primary cursor-pointer"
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
            placeholder={
              selectedMeta ? selectedMeta.default_targets.join(', ') : 'e.g. TWR-001, TWR-002'
            }
            list="tower-id-options"
            className="w-full rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs font-mono text-text-primary placeholder:text-text-muted"
          />
          <datalist id="tower-id-options">
            {towers.map((t) => (
              <option key={t.tower_id} value={t.tower_id} />
            ))}
          </datalist>
        </div>

        <div className="lg:col-span-2 space-y-1">
          <div className="flex items-center justify-between text-[11px]">
            <label htmlFor="severity-input" className="font-medium text-text-muted">
              Severity
            </label>
            <span className="font-mono tabular-nums text-text-primary">{severity.toFixed(2)}</span>
          </div>
          <input
            id="severity-input"
            type="range"
            min={0.1}
            max={1.0}
            step={0.05}
            value={severity}
            onChange={(e) => setSeverity(Number(e.target.value))}
            className="w-full accent-[#e52632] cursor-pointer"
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
            className="w-full rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs font-mono tabular-nums text-text-primary"
          />
        </div>

        <div className="sm:col-span-2 lg:col-span-2">
          <Button
            variant="primary"
            onClick={handleInject}
            disabled={injectMutation.isPending}
            className="w-full py-1.5"
          >
            <Flame className="h-3.5 w-3.5" aria-hidden="true" />
            {injectMutation.isPending ? 'Injecting...' : 'Inject Scenario'}
          </Button>
        </div>
      </div>

      {feedback && (
        <p
          role={feedback.kind === 'err' ? 'alert' : 'status'}
          className={`mt-2.5 text-xs rounded-md px-2.5 py-1.5 border ${
            feedback.kind === 'err'
              ? 'border-red-500/40 bg-red-500/10 text-red-200'
              : 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200'
          }`}
        >
          {feedback.text}
        </p>
      )}

      {activeScenarios.length > 0 && (
        <div className="mt-2.5 pt-2.5 border-t border-border-subtle flex flex-wrap gap-1.5">
          {activeScenarios.map((sc) => (
            <Badge
              key={sc.scenario_id}
              className="bg-red-500/12 text-red-200 border-red-500/35 font-mono text-[10px]"
            >
              {sc.scenario_type} [{sc.target_tower_ids.join(', ')}] ends T{sc.end_tick}
            </Badge>
          ))}
        </div>
      )}
    </Panel>
  )
}
