import { useEffect, useMemo } from 'react'
import { Activity, AlertTriangle, Flame, Radio, ServerCrash, Users } from 'lucide-react'
import { useNetworkHistoryQuery, useTopologyQuery } from '../api/queries'
import { useNocStore } from '../store/nocStore'
import { formatNum, formatPct } from '../utils/format'
import { LiveTelemetryCharts } from '../components/charts/LiveTelemetryCharts'
import { ScenarioControlBar } from '../components/telemetry/ScenarioControlBar'
import { NetworkTopologyGraph } from '../components/topology/NetworkTopologyGraph'
import { TowerDetailDrawer } from '../components/topology/TowerDetailDrawer'
import { Button, ErrorState, KpiCard, LoadingState, Panel } from '../components/ui/Primitives'
import type { TransferEdge } from '../types/api'

const EMPTY_TRANSFERS: TransferEdge[] = []

export function OverviewPage() {
  const summary = useNocStore((s) => s.summary)
  const runId = useNocStore((s) => s.runId)
  const stateVersion = useNocStore((s) => s.stateVersion)
  const towers = useNocStore((s) => s.towers)
  const edges = useNocStore((s) => s.edges)
  const activeAllocations = useNocStore((s) => s.activeAllocations)
  const historyPoints = useNocStore((s) => s.historyPoints)
  const liveMetricHistory = useNocStore((s) => s.liveMetricHistory)
  const selectedTowerId = useNocStore((s) => s.selectedTowerId)
  const setSelectedTowerId = useNocStore((s) => s.setSelectedTowerId)
  const hydrateTopology = useNocStore((s) => s.hydrateTopology)
  const setHistorySeed = useNocStore((s) => s.setHistorySeed)
  const previewBundle = useNocStore((s) => s.previewBundle)
  const previewStrategy = useNocStore((s) => s.previewStrategy)
  const previewIsFresh =
    previewBundle !== null &&
    previewBundle.run_id === runId &&
    previewBundle.state_version === stateVersion
  const previewTransfers = previewIsFresh
    ? previewStrategy === 'optimized'
      ? previewBundle.optimized.transfers
      : previewBundle.greedy.transfers
    : EMPTY_TRANSFERS

  const topoQuery = useTopologyQuery()
  const histQuery = useNetworkHistoryQuery(40)

  useEffect(() => {
    if (topoQuery.data) {
      hydrateTopology(topoQuery.data)
    }
  }, [topoQuery.data, hydrateTopology])

  useEffect(() => {
    if (histQuery.data && historyPoints.length === 0 && histQuery.data.items.length > 0) {
      setHistorySeed(histQuery.data.items)
    }
  }, [histQuery.data, historyPoints.length, setHistorySeed])

  // Real-telemetry sparkline series sourced strictly from live WebSocket summaries (zero fabrication).
  // Dynamic lower bounds ensure severe failures below 80% remain accurately visible instead of clamping.
  const sparklines = useMemo(() => {
    const computePctDomain = (values: number[], defaultFloor: number): [number, number] => {
      if (values.length === 0) return [defaultFloor, 100]
      const minVal = Math.min(...values)
      if (minVal >= defaultFloor) return [defaultFloor, 100]
      return [Math.max(0, Math.floor((minVal - 2) / 5) * 5), 100]
    }
    const health = liveMetricHistory.map((p) => p.network_health_score)
    const towerAvail = liveMetricHistory.map((p) => p.tower_availability_pct)
    const custAvail = liveMetricHistory.map((p) => p.customer_service_availability_pct)
    return {
      health,
      healthDomain: computePctDomain(health, 80),
      towerAvail,
      towerAvailDomain: computePctDomain(towerAvail, 75),
      custAvail,
      custAvailDomain: computePctDomain(custAvail, 80),
      served: liveMetricHistory.map((p) => p.total_served_customers),
      unserved: liveMetricHistory.map((p) => p.total_unserved_customers),
      critical: liveMetricHistory.map((p) => p.critical_incidents),
    }
  }, [liveMetricHistory])

  if (topoQuery.isLoading && towers.length === 0) {
    return <LoadingState label="Initializing 30-tower digital twin..." />
  }

  if (topoQuery.isError && towers.length === 0) {
    return (
      <ErrorState
        title="Backend unavailable"
        message={
          topoQuery.error instanceof Error
            ? topoQuery.error.message
            : 'Unable to reach NetPulse AI API'
        }
        onRetry={() => void topoQuery.refetch()}
      />
    )
  }

  const criticalCount = summary?.active_incidents_by_severity?.critical ?? 0
  const healthTone =
    !summary
      ? 'default'
      : summary.network_health_score >= 95
        ? 'healthy'
        : summary.network_health_score >= 85
          ? 'warning'
          : 'critical'

  const scrollToScenarios = () => {
    document.getElementById('scenario-controls')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  return (
    <div className="space-y-4">
      {/* Compact 6-card KPI strip with real liveMetricHistory sparklines */}
      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-2.5">
        <div className="rounded-lg ring-1 ring-border-strong/60 min-w-0">
          <KpiCard
            label="Network Health"
            value={summary ? summary.network_health_score.toFixed(1) : '—'}
            sublabel="Composite index (0–100)"
            tone={healthTone}
            icon={<Activity className="h-3.5 w-3.5" aria-hidden="true" />}
            sparklineData={sparklines.health}
            sparklineDomain={sparklines.healthDomain}
            title="Live composite health index (sparkline builds from live WS frames)"
          />
        </div>
        <div className="rounded-lg ring-1 ring-border-strong/60 min-w-0">
          <KpiCard
            label="Customer Availability"
            value={summary ? formatPct(summary.customer_service_availability_pct, 1) : '—'}
            sublabel="Served / native demand"
            tone={summary && summary.total_unserved_customers > 0 ? 'critical' : 'healthy'}
            icon={<Users className="h-3.5 w-3.5" aria-hidden="true" />}
            sparklineData={sparklines.custAvail}
            sparklineDomain={sparklines.custAvailDomain}
          />
        </div>
        <KpiCard
          label="Tower Availability"
          value={summary ? formatPct(summary.tower_availability_pct, 1) : '—'}
          sublabel={
            summary
              ? `${summary.total_towers - summary.offline_towers}/${summary.total_towers} online • ${summary.offline_towers} offline`
              : undefined
          }
          tone={summary && summary.offline_towers > 0 ? 'warning' : 'healthy'}
          icon={<Radio className="h-3.5 w-3.5" aria-hidden="true" />}
          sparklineData={sparklines.towerAvail}
          sparklineDomain={sparklines.towerAvailDomain}
        />
        <KpiCard
          label="Served Customers"
          value={summary ? formatNum(summary.total_served_customers) : '—'}
          sublabel={summary ? `of ${formatNum(summary.total_native_demand)} demand` : undefined}
          tone="info"
          sparklineData={sparklines.served}
        />
        <KpiCard
          label="Unserved Demand"
          value={summary ? formatNum(summary.total_unserved_customers) : '—'}
          sublabel={
            summary && summary.total_redistributed_users > 0
              ? `${formatNum(summary.total_redistributed_users)} redistributed`
              : 'Disconnected / overflow'
          }
          tone={summary && summary.total_unserved_customers > 0 ? 'critical' : 'default'}
          icon={<ServerCrash className="h-3.5 w-3.5" aria-hidden="true" />}
          sparklineData={sparklines.unserved}
        />
        <KpiCard
          label="Critical Incidents"
          value={summary ? String(criticalCount) : '—'}
          sublabel={summary ? `${summary.active_incident_count} total active` : undefined}
          tone={criticalCount > 0 ? 'critical' : 'default'}
          icon={<AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />}
          sparklineData={sparklines.critical}
        />
      </div>

      {/* Primary interactive topology placed directly beneath KPI cards */}
      <Panel
        compact
        title="Live Network Topology (30 Towers • 5 Metro Zones)"
        subtitle="Click any tower to inspect exact KPIs, neighbors, ML detection, and probable root cause. Synthetic metro coordinates."
        actions={
          <Button variant="secondary" size="xs" onClick={scrollToScenarios}>
            <Flame className="h-3 w-3 text-accent" aria-hidden="true" />
            Simulate Fault
          </Button>
        }
      >
        <NetworkTopologyGraph
          towers={towers}
          edges={edges}
          selectedTowerId={selectedTowerId}
          onSelectTower={setSelectedTowerId}
          activeAllocations={activeAllocations}
          previewTransfers={previewTransfers}
        />
      </Panel>

      {/* Scenario injection controls immediately below topology */}
      <div id="scenario-controls" className="scroll-mt-20">
        <ScenarioControlBar />
      </div>

      {/* Live telemetry charts */}
      <LiveTelemetryCharts points={historyPoints} />

      {/* Tower detail drawer */}
      <TowerDetailDrawer
        towerId={selectedTowerId}
        onClose={() => setSelectedTowerId(null)}
        onSelectTower={setSelectedTowerId}
      />
    </div>
  )
}
