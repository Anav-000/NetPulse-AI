import { memo, useMemo, useRef } from 'react'
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
  type ReactFlowInstance,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Maximize2 } from 'lucide-react'
import type {
  ActiveAllocation,
  TopologyEdge,
  TowerTelemetry,
  TransferEdge,
} from '../../types/api'
import { STATUS_META, ZONE_COLORS, ZONE_LABELS, formatRatioPct } from '../../utils/format'

interface TowerNodeData extends Record<string, unknown> {
  tower: TowerTelemetry
  selected: boolean
}

const TowerNode = memo(function TowerNode({ data }: NodeProps<Node<TowerNodeData>>) {
  const { tower, selected } = data
  const st = STATUS_META[tower.status]
  const zoneColor = ZONE_COLORS[tower.zone]

  return (
    <div
      style={{
        borderColor: selected ? '#f1f5f9' : st.border,
        backgroundColor: '#0f1623',
        boxShadow: selected ? '0 0 0 2px rgba(241,245,249,0.28)' : 'none',
      }}
      className="rounded-md border px-2 py-1.5 w-[108px] cursor-pointer transition-colors"
    >
      <Handle type="target" position={Position.Top} className="!opacity-0 !w-1 !h-1" />
      <div className="flex items-center justify-between gap-1">
        <span className="font-mono text-[10px] font-semibold text-text-primary leading-none">
          {tower.tower_id}
        </span>
        <span
          className="h-2 w-2 rounded-full shrink-0"
          style={{ backgroundColor: st.color }}
          title={st.label}
        />
      </div>
      <div className="mt-1 flex items-center justify-between gap-1">
        <span
          className="text-[9px] truncate"
          style={{ color: zoneColor }}
        >
          {tower.name}
        </span>
        <span className="font-mono text-[10px] tabular-nums text-text-secondary leading-none">
          {tower.status === 'outage' ? 'OFF' : formatRatioPct(tower.utilization, 0)}
        </span>
      </div>
      <Handle type="source" position={Position.Bottom} className="!opacity-0 !w-1 !h-1" />
    </div>
  )
})

const NODE_TYPES = { tower: TowerNode }

const NODE_MIN_DX = 124
const NODE_MIN_DY = 54

/**
 * Deterministic frontend-only spacing pass preserving synthetic geographic
 * ordering while eliminating card overlaps in dense metro clusters.
 */
function spreadOverlappingPositions(
  towers: TowerTelemetry[],
): Map<string, { x: number; y: number }> {
  const pos = towers.map((t) => ({ id: t.tower_id, x: t.x * 1.32, y: t.y * 1.25 }))

  for (let iter = 0; iter < 40; iter++) {
    let moved = false
    for (let i = 0; i < pos.length; i++) {
      for (let j = i + 1; j < pos.length; j++) {
        const a = pos[i]!
        const b = pos[j]!
        const dx = b.x - a.x
        const dy = b.y - a.y
        const overlapX = NODE_MIN_DX - Math.abs(dx)
        const overlapY = NODE_MIN_DY - Math.abs(dy)
        if (overlapX > 0 && overlapY > 0) {
          moved = true
          // Push apart along the axis requiring smaller displacement.
          if (overlapY < overlapX) {
            const sign = dy >= 0 ? 1 : -1
            const shift = overlapY / 2 + 1
            a.y -= sign * shift
            b.y += sign * shift
          } else {
            const sign = dx >= 0 ? 1 : -1
            const shift = overlapX / 2 + 1
            a.x -= sign * shift
            b.x += sign * shift
          }
        }
      }
    }
    if (!moved) break
  }

  return new Map(pos.map((p) => [p.id, { x: Math.round(p.x), y: Math.round(p.y) }]))
}

export function NetworkTopologyGraph({
  towers,
  edges,
  selectedTowerId,
  onSelectTower,
  activeAllocations = [],
  previewTransfers = [],
  heightClass = 'h-[470px]',
}: {
  towers: TowerTelemetry[]
  edges: TopologyEdge[]
  selectedTowerId: string | null
  onSelectTower: (towerId: string) => void
  activeAllocations?: ActiveAllocation[]
  previewTransfers?: TransferEdge[]
  heightClass?: string
}) {
  const flowRef = useRef<ReactFlowInstance<Node<TowerNodeData>, Edge> | null>(null)

  // Compute collision-free layout ONLY when tower coordinate topology changes (never per tick).
  const layoutKey = useMemo(
    () => towers.map((t) => `${t.tower_id}:${t.x}:${t.y}`).join('|'),
    [towers],
  )
  const positions = useMemo(() => spreadOverlappingPositions(towers), [layoutKey]) // eslint-disable-line react-hooks/exhaustive-deps

  const nodes: Node<TowerNodeData>[] = useMemo(
    () =>
      towers.map((tower) => ({
        id: tower.tower_id,
        type: 'tower',
        position: positions.get(tower.tower_id) ?? { x: tower.x, y: tower.y },
        data: { tower, selected: tower.tower_id === selectedTowerId },
        draggable: false,
      })),
    [towers, positions, selectedTowerId],
  )

  const flowEdges: Edge[] = useMemo(() => {
    const base: Edge[] = edges.map((e) => ({
      id: `base-${e.source}-${e.target}`,
      source: e.source,
      target: e.target,
      type: 'straight',
      selectable: false,
      style: { stroke: '#243041', strokeWidth: 1.2 },
    }))

    // Overlay active persistent recovery allocations (sky dashed).
    const activeOverlays: Edge[] = activeAllocations.map((a) => ({
      id: `alloc-${a.allocation_id}`,
      source: a.source_tower_id,
      target: a.target_tower_id,
      type: 'smoothstep',
      label: `${a.users}`,
      labelStyle: { fill: '#e0f2fe', fontSize: 10, fontFamily: 'monospace' },
      labelBgStyle: { fill: '#0c4a6e', fillOpacity: 0.9 },
      markerEnd: { type: MarkerType.ArrowClosed, color: '#38bdf8', width: 12, height: 12 },
      style: { stroke: '#38bdf8', strokeWidth: 2.2, strokeDasharray: '5 3' },
    }))

    // Overlay preview transfers (emerald/amber dashed) when inspecting a recovery plan.
    const previewOverlays: Edge[] = previewTransfers.map((t, idx) => ({
      id: `preview-${idx}-${t.source_tower_id}-${t.target_tower_id}`,
      source: t.source_tower_id,
      target: t.target_tower_id,
      type: 'smoothstep',
      animated: true,
      label: `+${t.users}`,
      labelStyle: { fill: '#ecfdf5', fontSize: 10, fontFamily: 'monospace', fontWeight: 600 },
      labelBgStyle: { fill: '#065f46', fillOpacity: 0.95 },
      markerEnd: { type: MarkerType.ArrowClosed, color: '#10b981', width: 14, height: 14 },
      style: { stroke: '#10b981', strokeWidth: 2.6, strokeDasharray: '6 3' },
    }))

    return [...base, ...activeOverlays, ...previewOverlays]
  }, [edges, activeAllocations, previewTransfers])

  const handleResetView = () => {
    void flowRef.current?.fitView({ padding: 0.14, duration: 200 })
  }

  return (
    <div className="flex flex-col gap-2">
      <div className={`relative w-full ${heightClass} rounded-md border border-border-subtle bg-canvas overflow-hidden`}>
        <ReactFlow
          nodes={nodes}
          edges={flowEdges}
          nodeTypes={NODE_TYPES}
          onInit={(inst) => {
            flowRef.current = inst
          }}
          onNodeClick={(_evt, node) => onSelectTower(node.id)}
          fitView
          fitViewOptions={{ padding: 0.14 }}
          minZoom={0.35}
          maxZoom={2.2}
          nodesDraggable={false}
          nodesConnectable={false}
          proOptions={{ hideAttribution: true }}
        >
          <Background color="#1a2435" gap={28} size={1} />
          <Controls showInteractive={false} className="!bg-surface !border-border-subtle !text-text-primary" />
        </ReactFlow>

        <button
          type="button"
          onClick={handleResetView}
          aria-label="Reset topology view"
          className="absolute top-2.5 right-2.5 z-10 inline-flex items-center gap-1 rounded border border-border-subtle bg-surface/95 px-2 py-1 text-[11px] font-medium text-text-secondary hover:text-text-primary hover:border-border-strong focus-visible:outline-2 focus-visible:outline-accent"
        >
          <Maximize2 className="h-3 w-3" aria-hidden="true" />
          Fit view
        </button>
      </div>

      {/* Status + zone legend */}
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5 px-1 text-[11px] text-text-secondary">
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
          {activeAllocations.length > 0 && (
            <span className="inline-flex items-center gap-1.5 text-sky-300">
              <span className="w-4 border-t-2 border-dashed border-sky-400" />
              Active offload
            </span>
          )}
          {previewTransfers.length > 0 && (
            <span className="inline-flex items-center gap-1.5 text-emerald-300">
              <span className="w-4 border-t-2 border-dashed border-emerald-400" />
              Preview transfer
            </span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {Object.entries(ZONE_LABELS).map(([id, label]) => (
            <span
              key={id}
              className="text-[10px]"
              style={{ color: ZONE_COLORS[id as keyof typeof ZONE_COLORS] }}
            >
              {label}
            </span>
          ))}
        </div>
      </div>
    </div>
  )
}
