import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Background,
  BackgroundVariant,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ViewportPortal,
  type Edge,
  type Node,
  type NodeProps,
  type ReactFlowInstance,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import {
  Crosshair,
  Layers,
  Maximize2,
  Minimize2,
  Radio,
  Search,
  X,
} from 'lucide-react'
import type {
  ActiveAllocation,
  TopologyEdge,
  TowerStatus,
  TowerTelemetry,
  TransferEdge,
  ZoneId,
} from '../../types/api'
import {
  STATUS_META,
  ZONE_BG_TINTS,
  ZONE_COLORS,
  ZONE_LABELS,
  formatRatioPct,
} from '../../utils/format'
import {
  TOWER_NODE_HEIGHT,
  TOWER_NODE_WIDTH,
  computeZoneHulls,
  filterTowerIds,
  spreadOverlappingPositions,
} from './topologyLayout'

interface TowerNodeData extends Record<string, unknown> {
  tower: TowerTelemetry
  selected: boolean
  dimmed: boolean
  isOffloadSource: boolean
  isOffloadTarget: boolean
}

/** Recognizable minimalist telecom lattice-mast SVG icon (zero carrier branding). */
function CellTowerGlyph({ status, color }: { status: TowerStatus; color: string }) {
  const isOutage = status === 'outage'
  return (
    <svg
      viewBox="0 0 28 28"
      fill="none"
      aria-hidden="true"
      className="h-7 w-7 shrink-0"
    >
      {/* Subtle circular status beacon backdrop */}
      <circle
        cx="14"
        cy="11"
        r="9.5"
        fill={isOutage ? 'rgba(239,68,68,0.16)' : 'rgba(16,24,39,0.8)'}
        stroke={color}
        strokeWidth={isOutage ? '1.6' : '1.1'}
        strokeOpacity={isOutage ? '0.85' : '0.45'}
      />
      {/* Signal arcs (omitted/dimmed when offline) */}
      {!isOutage && (
        <>
          <path
            d="M9.6 7.4a5.2 5.2 0 0 0 0 7.2M18.4 7.4a5.2 5.2 0 0 1 0 7.2"
            stroke={color}
            strokeWidth="1.25"
            strokeLinecap="round"
            strokeOpacity="0.85"
          />
          <path
            d="M11.6 9.3a2.6 2.6 0 0 0 0 3.4M16.4 9.3a2.6 2.6 0 0 1 0 3.4"
            stroke={color}
            strokeWidth="1.25"
            strokeLinecap="round"
          />
        </>
      )}
      {/* Lattice mast silhouette */}
      <path
        d="M14 11.5v13M10.5 24.5h7M11.8 24.5l2.2-10.5 2.2 10.5M12.3 20.5h3.4M12.9 17.5h2.2"
        stroke={isOutage ? '#fca5a5' : '#cbd5e1'}
        strokeWidth="1.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Antenna head or outage X */}
      {isOutage ? (
        <path
          d="M10.5 6.8l7 7M17.5 6.8l-7 7"
          stroke="#ef4444"
          strokeWidth="1.9"
          strokeLinecap="round"
        />
      ) : (
        <circle cx="14" cy="11" r="1.8" fill={color} />
      )}
    </svg>
  )
}

const TowerNode = memo(function TowerNode({ data }: NodeProps<Node<TowerNodeData>>) {
  const { tower, selected, dimmed, isOffloadSource, isOffloadTarget } = data
  const st = STATUS_META[tower.status]
  const zoneColor = ZONE_COLORS[tower.zone]
  const isOutage = tower.status === 'outage'
  const utilPct = Math.max(0, Math.min(100, Math.round(tower.utilization * 100)))

  return (
    <div
      style={{
        width: TOWER_NODE_WIDTH,
        height: TOWER_NODE_HEIGHT,
        borderColor: selected ? '#f1f5f9' : isOutage ? '#ef4444' : st.border,
        backgroundColor: isOutage ? '#1c1015' : '#101827',
        opacity: dimmed ? 0.24 : 1,
        boxShadow: selected
          ? '0 0 0 2px rgba(241, 245, 249, 0.36), 0 6px 18px rgba(2, 6, 15, 0.6)'
          : isOutage
            ? '0 0 0 1px rgba(239, 68, 68, 0.32), 0 4px 12px rgba(2, 6, 15, 0.5)'
            : '0 2px 8px rgba(2, 6, 15, 0.45)',
      }}
      className="relative rounded-md border px-2 py-1.5 cursor-pointer transition-[opacity,border-color,box-shadow] duration-150 select-none"
    >
      <Handle type="target" position={Position.Top} className="!opacity-0 !w-1 !h-1" />

      {/* Header row: Tower glyph + readable ID + status dot */}
      <div className="flex items-center gap-1.5">
        <CellTowerGlyph status={tower.status} color={st.color} />
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-1">
            <span className="font-mono text-[11px] font-semibold text-text-primary leading-none tracking-tight">
              {tower.tower_id}
            </span>
            <span
              className="h-2 w-2 rounded-full shrink-0"
              style={{ backgroundColor: st.color }}
              title={st.label}
            />
          </div>
          <div className="mt-1 flex items-center gap-1 min-w-0">
            <span
              className="h-1.5 w-1.5 rounded-full shrink-0"
              style={{ backgroundColor: zoneColor }}
              aria-hidden="true"
            />
            <span className="text-[10px] font-medium text-slate-300 truncate leading-none">
              {tower.name}
            </span>
          </div>
        </div>
      </div>

      {/* Footer: Utilization micro-bar with 85% safe ceiling tick */}
      <div className="mt-1.5 flex items-center gap-1.5">
        <div className="relative h-1.5 flex-1 rounded-full bg-[#1e2c42] overflow-hidden">
          {!isOutage && (
            <div
              className="h-full rounded-full transition-[width] duration-150"
              style={{
                width: `${utilPct}%`,
                backgroundColor: st.color,
              }}
            />
          )}
          {/* 85% safe-allocation threshold marker */}
          <span
            aria-hidden="true"
            className="absolute top-0 bottom-0 w-px bg-slate-300/60"
            style={{ left: '85%' }}
          />
        </div>
        <span
          className={`font-mono text-[10px] font-semibold tabular-nums leading-none shrink-0 ${
            isOutage ? 'text-red-300' : 'text-text-primary'
          }`}
        >
          {isOutage ? 'OFF' : formatRatioPct(tower.utilization, 0)}
        </span>
      </div>

      {/* Offload / anomaly corner micro-badges */}
      {(isOffloadSource || isOffloadTarget || tower.is_anomaly) && (
        <div className="absolute -top-2 right-1.5 flex items-center gap-1 pointer-events-none">
          {tower.is_anomaly && !isOutage && (
            <span className="rounded bg-amber-500/90 px-1 py-[1px] font-mono text-[8px] font-bold text-slate-950 leading-none">
              ANOM
            </span>
          )}
          {isOffloadSource && (
            <span className="rounded bg-red-600/95 px-1 py-[1px] font-mono text-[8px] font-bold text-white leading-none">
              OUT
            </span>
          )}
          {isOffloadTarget && (
            <span className="rounded bg-cyan-500/95 px-1 py-[1px] font-mono text-[8px] font-bold text-slate-950 leading-none">
              IN
            </span>
          )}
        </div>
      )}

      <Handle type="source" position={Position.Bottom} className="!opacity-0 !w-1 !h-1" />
    </div>
  )
})

const NODE_TYPES = { tower: TowerNode }
const EMPTY_ALLOCATIONS: ActiveAllocation[] = []
const EMPTY_TRANSFERS: TransferEdge[] = []
// @xyflow/react v13 treats numeric padding as raw pixels (Math.floor(0.24) === 0px).
// Use explicit pixel strings with extra top clearance for synthetic zone hull labels.
const FIT_VIEW_PADDING = { top: '44px', right: '32px', bottom: '28px', left: '32px' } as const
const FIT_VIEW_OPTIONS = { padding: FIT_VIEW_PADDING } as const

const ZONE_IDS: ZoneId[] = [
  'core_cbd',
  'tech_corridor',
  'dense_residential',
  'transit_ring',
  'suburban_edge',
]

export function NetworkTopologyGraph({
  towers,
  edges,
  selectedTowerId,
  onSelectTower,
  activeAllocations = EMPTY_ALLOCATIONS,
  previewTransfers = EMPTY_TRANSFERS,
  heightClass = 'h-[500px] sm:h-[520px] xl:h-[560px]',
  showToolbar = true,
}: {
  towers: TowerTelemetry[]
  edges: TopologyEdge[]
  selectedTowerId: string | null
  onSelectTower: (towerId: string) => void
  activeAllocations?: ActiveAllocation[]
  previewTransfers?: TransferEdge[]
  heightClass?: string
  showToolbar?: boolean
}) {
  const flowRef = useRef<ReactFlowInstance<Node<TowerNodeData>, Edge> | null>(null)
  const hasFittedRef = useRef(false)

  // Filter & display state lives locally so incoming WebSocket ticks never reset it.
  const [search, setSearch] = useState('')
  const [zoneFilter, setZoneFilter] = useState<ZoneId | 'all'>('all')
  const [statusFilter, setStatusFilter] = useState<TowerStatus | 'all'>('all')
  const [showZoneHulls, setShowZoneHulls] = useState(true)
  const [showCoverageRings, setShowCoverageRings] = useState(false)
  const [isFullscreen, setIsFullscreen] = useState(false)

  // Close fullscreen cleanly with Escape key.
  useEffect(() => {
    if (!isFullscreen) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setIsFullscreen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [isFullscreen])

  // Compute collision-free layout & zone hulls ONLY when tower coordinate topology changes.
  const layoutKey = useMemo(
    () => towers.map((t) => `${t.tower_id}:${t.zone}:${t.x}:${t.y}`).join('|'),
    [towers],
  )
  const positions = useMemo(
    () => spreadOverlappingPositions(towers),
    [layoutKey], // eslint-disable-line react-hooks/exhaustive-deps
  )
  const zoneHulls = useMemo(
    () => computeZoneHulls(towers, positions),
    [layoutKey, positions], // eslint-disable-line react-hooks/exhaustive-deps
  )

  const { matchedIds, hasActiveFilters } = useMemo(
    () => filterTowerIds(towers, { search, zone: zoneFilter, status: statusFilter }),
    [towers, search, zoneFilter, statusFilter],
  )

  // Track active offload endpoints for compact node badges.
  const { offloadSources, offloadTargets } = useMemo(() => {
    const src = new Set<string>()
    const tgt = new Set<string>()
    for (const a of activeAllocations) {
      src.add(a.source_tower_id)
      tgt.add(a.target_tower_id)
    }
    for (const p of previewTransfers) {
      src.add(p.source_tower_id)
      tgt.add(p.target_tower_id)
    }
    return { offloadSources: src, offloadTargets: tgt }
  }, [activeAllocations, previewTransfers])

  // Highlight base adjacency links connected to the selected tower.
  const neighborIds = useMemo(() => {
    const s = new Set<string>()
    if (!selectedTowerId) return s
    for (const e of edges) {
      if (e.source === selectedTowerId) s.add(e.target)
      else if (e.target === selectedTowerId) s.add(e.source)
    }
    return s
  }, [edges, selectedTowerId])

  const nodes: Node<TowerNodeData>[] = useMemo(
    () =>
      towers.map((tower) => ({
        id: tower.tower_id,
        type: 'tower',
        position: positions.get(tower.tower_id) ?? { x: tower.x, y: tower.y },
        // Provide explicit deterministic dimensions so @xyflow/react v13 nodeHasDimensions()
        // is always true on controlled updates (prevents ResizeObserver visibility:hidden races).
        width: TOWER_NODE_WIDTH,
        height: TOWER_NODE_HEIGHT,
        initialWidth: TOWER_NODE_WIDTH,
        initialHeight: TOWER_NODE_HEIGHT,
        data: {
          tower,
          selected: tower.tower_id === selectedTowerId,
          dimmed: hasActiveFilters && !matchedIds.has(tower.tower_id),
          isOffloadSource: offloadSources.has(tower.tower_id),
          isOffloadTarget: offloadTargets.has(tower.tower_id),
        },
        draggable: false,
      })),
    [towers, positions, selectedTowerId, hasActiveFilters, matchedIds, offloadSources, offloadTargets],
  )

  const flowEdges: Edge[] = useMemo(() => {
    const base: Edge[] = edges.map((e) => {
      const touchesSelected =
        selectedTowerId !== null &&
        (e.source === selectedTowerId || e.target === selectedTowerId)
      const dimmed =
        hasActiveFilters && (!matchedIds.has(e.source) && !matchedIds.has(e.target))

      return {
        id: `base-${e.source}-${e.target}`,
        source: e.source,
        target: e.target,
        type: 'straight',
        selectable: false,
        style: {
          stroke: touchesSelected ? '#64748b' : '#2d3f5a',
          strokeWidth: touchesSelected ? 2 : 1.25,
          opacity: dimmed ? 0.18 : touchesSelected ? 0.95 : 0.78,
        },
      }
    })

    // Applied active persistent allocations: CYAN + LONG-DASH pattern (8 5).
    const activeOverlays: Edge[] = activeAllocations.map((a) => ({
      id: `alloc-${a.allocation_id}`,
      source: a.source_tower_id,
      target: a.target_tower_id,
      type: 'smoothstep',
      className: 'noc-flow-animated',
      label: `${a.users} live`,
      labelStyle: { fill: '#ecfeff', fontSize: 10, fontFamily: 'monospace', fontWeight: 600 },
      labelBgStyle: { fill: '#083344', fillOpacity: 0.95 },
      labelBgPadding: [4, 2] as [number, number],
      labelBgBorderRadius: 3,
      markerEnd: { type: MarkerType.ArrowClosed, color: '#22d3ee', width: 13, height: 13 },
      style: {
        stroke: '#22d3ee',
        strokeWidth: 2.5,
        strokeDasharray: '10 6',
      },
    }))

    // Projected preview transfers: EMERALD + SHORT-DOT pattern (3 5) with rounded caps.
    const previewOverlays: Edge[] = previewTransfers.map((t, idx) => ({
      id: `preview-${idx}-${t.source_tower_id}-${t.target_tower_id}`,
      source: t.source_tower_id,
      target: t.target_tower_id,
      type: 'smoothstep',
      className: 'noc-flow-animated',
      label: `+${t.users} proj`,
      labelStyle: { fill: '#ecfdf5', fontSize: 10, fontFamily: 'monospace', fontWeight: 700 },
      labelBgStyle: { fill: '#052e1f', fillOpacity: 0.96 },
      labelBgPadding: [4, 2] as [number, number],
      labelBgBorderRadius: 3,
      markerEnd: { type: MarkerType.ArrowClosed, color: '#10b981', width: 14, height: 14 },
      style: {
        stroke: '#10b981',
        strokeWidth: 2.8,
        strokeDasharray: '3 5',
        strokeLinecap: 'round',
      },
    }))

    return [...base, ...activeOverlays, ...previewOverlays]
  }, [
    edges,
    activeAllocations,
    previewTransfers,
    selectedTowerId,
    hasActiveFilters,
    matchedIds,
  ])

  const handleInit = useCallback((inst: ReactFlowInstance<Node<TowerNodeData>, Edge>) => {
    flowRef.current = inst
    if (!hasFittedRef.current && towers.length > 0) {
      hasFittedRef.current = true
      requestAnimationFrame(() => {
        void inst.fitView({ padding: FIT_VIEW_PADDING })
      })
    }
  }, [towers.length])

  // Fit view only on initial tower load (never on subsequent WS telemetry ticks).
  useEffect(() => {
    if (towers.length > 0 && flowRef.current && !hasFittedRef.current) {
      hasFittedRef.current = true
      const inst = flowRef.current
      requestAnimationFrame(() => {
        void inst.fitView({ padding: FIT_VIEW_PADDING })
      })
    }
  }, [towers.length])

  const handleResetView = () => {
    void flowRef.current?.fitView({ padding: FIT_VIEW_PADDING, duration: 220 })
  }

  const handleSearchKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== 'Enter') return
    const first = towers.find((t) => matchedIds.has(t.tower_id))
    if (!first) return
    onSelectTower(first.tower_id)
    const p = positions.get(first.tower_id)
    if (p && flowRef.current) {
      void flowRef.current.setCenter(
        p.x + TOWER_NODE_WIDTH / 2,
        p.y + TOWER_NODE_HEIGHT / 2,
        { zoom: Math.max(flowRef.current.getZoom(), 1.05), duration: 250 },
      )
    }
  }

  const clearFilters = () => {
    setSearch('')
    setZoneFilter('all')
    setStatusFilter('all')
  }

  // Keep counts live for quick status filter chip feedback.
  const statusCounts = useMemo(() => {
    const counts: Record<TowerStatus, number> = {
      operational: 0,
      degraded: 0,
      congested: 0,
      outage: 0,
    }
    for (const t of towers) counts[t.status] += 1
    return counts
  }, [towers])

  const containerClass = isFullscreen
    ? 'fixed inset-0 z-50 bg-canvas p-4 flex flex-col gap-2.5'
    : 'flex flex-col gap-2.5'

  const canvasHeightClass = isFullscreen ? 'flex-1 min-h-0' : heightClass

  return (
    <div
      className={containerClass}
      role={isFullscreen ? 'dialog' : undefined}
      aria-modal={isFullscreen ? 'true' : undefined}
      aria-label={isFullscreen ? 'Fullscreen network topology' : undefined}
    >
      {/* Interactive filter & display toolbar */}
      {showToolbar && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2 min-w-0 flex-1">
            {/* Tower search */}
            <div className="relative w-full sm:w-44">
              <Search
                className="h-3.5 w-3.5 text-text-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none"
                aria-hidden="true"
              />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={handleSearchKeyDown}
                placeholder="Search ID or name..."
                aria-label="Search topology towers"
                className="w-full rounded-md border border-border-subtle bg-surface-elevated pl-8 pr-7 py-1 text-xs text-text-primary placeholder:text-text-muted focus-visible:outline-2 focus-visible:outline-accent"
              />
              {search && (
                <button
                  type="button"
                  onClick={() => setSearch('')}
                  aria-label="Clear tower search"
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-text-muted hover:text-text-primary cursor-pointer"
                >
                  <X className="h-3 w-3" aria-hidden="true" />
                </button>
              )}
            </div>

            {/* Zone selector */}
            <select
              aria-label="Filter topology by zone"
              value={zoneFilter}
              onChange={(e) => setZoneFilter(e.target.value as ZoneId | 'all')}
              className="rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-1 text-xs text-text-primary cursor-pointer"
            >
              <option value="all">All 5 Zones</option>
              {ZONE_IDS.map((z) => (
                <option key={z} value={z}>
                  {ZONE_LABELS[z]}
                </option>
              ))}
            </select>

            {/* Status selector */}
            <select
              aria-label="Filter topology by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as TowerStatus | 'all')}
              className="rounded-md border border-border-subtle bg-surface-elevated px-2.5 py-1 text-xs text-text-primary cursor-pointer"
            >
              <option value="all">All Statuses ({towers.length})</option>
              <option value="operational">Healthy ({statusCounts.operational})</option>
              <option value="degraded">Degraded ({statusCounts.degraded})</option>
              <option value="congested">Congested ({statusCounts.congested})</option>
              <option value="outage">Offline ({statusCounts.outage})</option>
            </select>

            {hasActiveFilters && (
              <div className="inline-flex items-center gap-1.5 text-[11px] font-mono text-text-secondary">
                <span>
                  {matchedIds.size}/{towers.length} matched
                </span>
                <button
                  type="button"
                  onClick={clearFilters}
                  className="text-status-info hover:underline font-sans cursor-pointer"
                >
                  Clear
                </button>
              </div>
            )}
          </div>

          {/* Layer toggles */}
          <div className="flex flex-wrap items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={() => setShowZoneHulls((v) => !v)}
              aria-pressed={showZoneHulls}
              className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                showZoneHulls
                  ? 'border-status-info/50 bg-cyan-500/10 text-cyan-200'
                  : 'border-border-subtle bg-surface-elevated text-text-secondary hover:text-text-primary'
              }`}
            >
              <Layers className="h-3 w-3" aria-hidden="true" />
              Zones
            </button>
            <button
              type="button"
              onClick={() => setShowCoverageRings((v) => !v)}
              aria-pressed={showCoverageRings}
              title="Toggle illustrative coverage rings (not actual RF propagation predictions)"
              className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                showCoverageRings
                  ? 'border-emerald-500/50 bg-emerald-500/10 text-emerald-200'
                  : 'border-border-subtle bg-surface-elevated text-text-secondary hover:text-text-primary'
              }`}
            >
              <Radio className="h-3 w-3" aria-hidden="true" />
              Rings
            </button>
            <button
              type="button"
              onClick={handleResetView}
              aria-label="Fit topology to view"
              className="inline-flex items-center gap-1 rounded-md border border-border-subtle bg-surface-elevated px-2 py-1 text-[11px] font-medium text-text-secondary hover:text-text-primary hover:border-border-strong cursor-pointer"
            >
              <Crosshair className="h-3 w-3" aria-hidden="true" />
              Fit
            </button>
            <button
              type="button"
              onClick={() => setIsFullscreen((v) => !v)}
              aria-label={isFullscreen ? 'Exit fullscreen topology' : 'Expand topology fullscreen'}
              className="inline-flex items-center gap-1 rounded-md border border-border-subtle bg-surface-elevated px-2 py-1 text-[11px] font-medium text-text-secondary hover:text-text-primary hover:border-border-strong cursor-pointer"
            >
              {isFullscreen ? (
                <>
                  <Minimize2 className="h-3 w-3" aria-hidden="true" />
                  Exit
                </>
              ) : (
                <>
                  <Maximize2 className="h-3 w-3" aria-hidden="true" />
                  Full
                </>
              )}
            </button>
          </div>
        </div>
      )}

      {/* Main interactive React Flow canvas */}
      <div
        className={`relative w-full ${canvasHeightClass} rounded-lg border border-border-subtle bg-surface-overlay overflow-hidden`}
      >
        <ReactFlow
          nodes={nodes}
          edges={flowEdges}
          nodeTypes={NODE_TYPES}
          onInit={handleInit}
          onNodeClick={(_evt, node) => onSelectTower(node.id)}
          fitView
          fitViewOptions={FIT_VIEW_OPTIONS}
          minZoom={0.3}
          maxZoom={2.2}
          nodesDraggable={false}
          nodesConnectable={false}
          proOptions={{ hideAttribution: true }}
        >
          <Background
            variant={BackgroundVariant.Lines}
            color="#111a2b"
            gap={44}
            lineWidth={1}
          />

          {/* Metro zone hulls + optional illustrative RF coverage rings locked to pan/zoom viewport */}
          <ViewportPortal>
            <svg className="noc-topology-overlay" width="1" height="1" aria-hidden="true">
              {showZoneHulls &&
                zoneHulls.map((h) => {
                  const tint = ZONE_BG_TINTS[h.zone]
                  const labelColor = ZONE_COLORS[h.zone]
                  const zoneDimmed = zoneFilter !== 'all' && zoneFilter !== h.zone
                  return (
                    <g
                      key={h.zone}
                      style={{ opacity: zoneDimmed ? 0.25 : 1, transition: 'opacity 150ms' }}
                    >
                      <path
                        d={h.pathD}
                        fill={tint.fill}
                        stroke={tint.stroke}
                        strokeWidth={1.35}
                        strokeDasharray="6 4"
                      />
                      <text
                        x={h.labelX}
                        y={h.labelY}
                        textAnchor="middle"
                        fill={labelColor}
                        fontSize={11}
                        fontWeight={600}
                        fontFamily="ui-monospace, SFMono-Regular, Consolas, monospace"
                        letterSpacing="0.06em"
                        style={{ opacity: 0.92 }}
                      >
                        {ZONE_LABELS[h.zone].toUpperCase()} ({h.towerCount})
                      </text>
                    </g>
                  )
                })}

              {showCoverageRings &&
                towers.map((t) => {
                  const p = positions.get(t.tower_id)
                  if (!p) return null
                  const cx = p.x + TOWER_NODE_WIDTH / 2
                  const cy = p.y + TOWER_NODE_HEIGHT / 2
                  const color = STATUS_META[t.status].color
                  const isDimmed = hasActiveFilters && !matchedIds.has(t.tower_id)
                  return (
                    <g key={`ring-${t.tower_id}`} style={{ opacity: isDimmed ? 0.1 : 0.36 }}>
                      <circle
                        cx={cx}
                        cy={cy}
                        r={92}
                        fill="none"
                        stroke={color}
                        strokeWidth={1}
                        strokeDasharray="4 4"
                      />
                      <circle
                        cx={cx}
                        cy={cy}
                        r={62}
                        fill={t.status === 'outage' ? 'rgba(239,68,68,0.08)' : 'none'}
                        stroke={color}
                        strokeWidth={0.8}
                        strokeOpacity={0.65}
                      />
                    </g>
                  )
                })}
            </svg>
          </ViewportPortal>

          <Controls showInteractive={false} className="noc-flow-controls" />
        </ReactFlow>

        {/* Selected tower quick hint */}
        {selectedTowerId && neighborIds.size > 0 && (
          <div className="absolute top-2.5 left-2.5 z-10 pointer-events-none rounded border border-border-strong bg-surface/90 px-2 py-1 text-[10px] font-mono text-text-secondary">
            Selected: <span className="text-text-primary font-semibold">{selectedTowerId}</span>{' '}
            • {neighborIds.size} direct neighbors highlighted
          </div>
        )}

        {/* Quick fit button for embedded views without toolbar */}
        {!showToolbar && (
          <button
            type="button"
            onClick={handleResetView}
            aria-label="Reset topology view"
            className="absolute top-2.5 right-2.5 z-10 inline-flex items-center gap-1 rounded border border-border-subtle bg-surface/95 px-2 py-1 text-[11px] font-medium text-text-secondary hover:text-text-primary hover:border-border-strong cursor-pointer"
          >
            <Crosshair className="h-3 w-3" aria-hidden="true" />
            Fit view
          </button>
        )}
      </div>

      {/* Clear legend: status + distinct color/line-style transfer paths + synthetic zones + grid disclaimer */}
      <div className="flex flex-col gap-1.5 px-1 text-[11px] text-text-secondary">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5">
          <div className="flex flex-wrap items-center gap-3">
            {(['operational', 'degraded', 'congested', 'outage'] as const).map((status) => (
              <span key={status} className="inline-flex items-center gap-1.5">
                <span
                  className="h-2 w-2 rounded-full"
                  style={{ backgroundColor: STATUS_META[status].color }}
                />
                <span>{STATUS_META[status].label}</span>
              </span>
            ))}
            <span className="inline-flex items-center gap-1.5 text-cyan-300" title="Applied active recovery offloads">
              <svg width="24" height="6" aria-hidden="true">
                <line
                  x1="0"
                  y1="3"
                  x2="24"
                  y2="3"
                  stroke="#22d3ee"
                  strokeWidth="2.4"
                  strokeDasharray="8 4"
                />
              </svg>
              Applied offload
            </span>
            <span className="inline-flex items-center gap-1.5 text-emerald-300" title="Projected recovery preview transfers">
              <svg width="24" height="6" aria-hidden="true">
                <line
                  x1="0"
                  y1="3"
                  x2="24"
                  y2="3"
                  stroke="#10b981"
                  strokeWidth="2.6"
                  strokeDasharray="2.5 4.5"
                  strokeLinecap="round"
                />
              </svg>
              Projected transfer
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            {ZONE_IDS.map((id) => (
              <span
                key={id}
                className="inline-flex items-center gap-1 text-[10px] font-mono"
                style={{ color: ZONE_COLORS[id] }}
              >
                <span
                  className="h-1.5 w-1.5 rounded-sm"
                  style={{ backgroundColor: ZONE_COLORS[id] }}
                  aria-hidden="true"
                />
                {ZONE_LABELS[id]}
              </span>
            ))}
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] font-mono text-text-muted border-t border-border-subtle/50 pt-1">
          <span>Synthetic Metro Grid — Not Real Coordinates</span>
          {showCoverageRings && (
            <span className="text-emerald-300">Illustrative rings (not RF predictions)</span>
          )}
        </div>
      </div>
    </div>
  )
}
