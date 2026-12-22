import { Badge } from '../ui/Primitives'

/**
 * Clean inline SVG visualization of the exhaustive-verified 4-node shared-capacity
 * contention experiment from backend/tests/test_optimization.py:
 *   S1 (outage, demand 80) -> R_BIG only (1.0 km)
 *   S2 (outage, demand 120) -> R_BIG (1.0 km) & R_ALT (1.5 km)
 *   R_BIG safe headroom = 120 (85% of 200 minus 50 native)
 *   R_ALT safe headroom = 80 (85% of 200 minus 90 native)
 */
export function ContentionDiagram({
  exhaustiveOptimal,
  milpRestored,
  greedyRestored,
  greedyUnserved,
}: {
  exhaustiveOptimal: number
  milpRestored: number
  greedyRestored: number
  greedyUnserved: number
}) {
  return (
    <div className="rounded-lg border border-border-subtle bg-surface-elevated/70 p-4 space-y-3">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div>
          <h3 className="text-sm font-semibold text-text-primary">
            4-Node Shared-Capacity Contention Experiment
          </h3>
          <p className="text-xs text-text-secondary mt-0.5">
            Safe cap = <span className="font-mono text-text-primary">170</span> (85% of 200) per receiver.{' '}
            <span className="font-mono text-text-primary">R_BIG</span> has{' '}
            <span className="font-mono text-text-primary">120</span> headroom;{' '}
            <span className="font-mono text-text-primary">R_ALT</span> has{' '}
            <span className="font-mono text-text-primary">80</span> headroom.
          </p>
        </div>
        <Badge className="bg-emerald-500/15 text-emerald-200 border-emerald-500/40">
          Exhaustive Optimum: {exhaustiveOptimal} / 200
        </Badge>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
        {/* Greedy side */}
        <div className="rounded-md border border-amber-500/35 bg-surface p-3 space-y-2">
          <div className="flex items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-amber-200">Greedy Baseline (Myopic Order)</span>
            <span className="font-mono font-semibold text-amber-300 tabular-nums">
              {greedyRestored}/200 • {greedyUnserved} stranded
            </span>
          </div>
          <svg viewBox="0 0 360 156" className="w-full h-auto" role="img" aria-label="Greedy fills R_BIG with S2 first, stranding all 80 users on S1">
            {/* Edges */}
            <line x1="94" y1="42" x2="256" y2="42" stroke="#ef4444" strokeWidth="2" strokeDasharray="4 4" />
            <rect x="133" y="27" width="84" height="18" rx="4" fill="#2a1216" stroke="#ef4444" strokeOpacity="0.6" />
            <text x="175" y="39" textAnchor="middle" fill="#fca5a5" fontSize="9.5" fontFamily="monospace" fontWeight="600">
              0 (blocked)
            </text>

            <line x1="94" y1="112" x2="256" y2="48" stroke="#f59e0b" strokeWidth="2.8" />
            <rect x="135" y="69" width="80" height="18" rx="4" fill="#291d0b" stroke="#f59e0b" strokeOpacity="0.7" />
            <text x="175" y="81" textAnchor="middle" fill="#fde68a" fontSize="9.5" fontFamily="monospace" fontWeight="700">
              S2 → 120
            </text>

            <line x1="94" y1="118" x2="256" y2="118" stroke="#364761" strokeWidth="1.4" strokeDasharray="3 3" />
            <text x="175" y="132" textAnchor="middle" fill="#70829a" fontSize="9" fontFamily="monospace">
              0 (unused)
            </text>

            {/* Nodes */}
            <NodeBox x={12} y={20} id="S1" sub="Outage • 80" note="80 stranded" tone="critical" />
            <NodeBox x={12} y={92} id="S2" sub="Outage • 120" note="Processed 1st" tone="warning" />
            <NodeBox x={256} y={20} id="R_BIG" sub="Free: 120 → 0" note="Full (170/200)" tone="full" />
            <NodeBox x={256} y={92} id="R_ALT" sub="Free: 80 → 80" note="Idle capacity" tone="idle" />
          </svg>
        </div>

        {/* HiGHS MILP side */}
        <div className="rounded-md border border-emerald-500/35 bg-surface p-3 space-y-2">
          <div className="flex items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-emerald-200">HiGHS MILP (Joint Optimum)</span>
            <span className="font-mono font-semibold text-emerald-300 tabular-nums">
              {milpRestored}/200 • 0 stranded
            </span>
          </div>
          <svg viewBox="0 0 360 156" className="w-full h-auto" role="img" aria-label="HiGHS MILP jointly allocates S1 80 to R_BIG, S2 40 to R_BIG, and S2 80 to R_ALT restoring all 200 customers">
            {/* Edges */}
            <line x1="94" y1="42" x2="256" y2="42" stroke="#10b981" strokeWidth="2.8" />
            <rect x="142" y="25" width="66" height="18" rx="4" fill="#06281c" stroke="#10b981" strokeOpacity="0.8" />
            <text x="175" y="37" textAnchor="middle" fill="#a7f3d0" fontSize="9.5" fontFamily="monospace" fontWeight="700">
              S1 → 80
            </text>

            <line x1="94" y1="112" x2="256" y2="48" stroke="#22d3ee" strokeWidth="2.2" />
            <rect x="142" y="69" width="66" height="18" rx="4" fill="#082a38" stroke="#22d3ee" strokeOpacity="0.7" />
            <text x="175" y="81" textAnchor="middle" fill="#a5f3fc" fontSize="9.5" fontFamily="monospace" fontWeight="600">
              S2 → 40
            </text>

            <line x1="94" y1="118" x2="256" y2="118" stroke="#10b981" strokeWidth="2.8" />
            <rect x="142" y="109" width="66" height="18" rx="4" fill="#06281c" stroke="#10b981" strokeOpacity="0.8" />
            <text x="175" y="121" textAnchor="middle" fill="#a7f3d0" fontSize="9.5" fontFamily="monospace" fontWeight="700">
              S2 → 80
            </text>

            {/* Nodes */}
            <NodeBox x={12} y={20} id="S1" sub="Outage • 80" note="100% restored" tone="healthy" />
            <NodeBox x={12} y={92} id="S2" sub="Outage • 120" note="Split optimally" tone="healthy" />
            <NodeBox x={256} y={20} id="R_BIG" sub="Free: 120 → 0" note="Safe (170/200)" tone="fullOk" />
            <NodeBox x={256} y={92} id="R_ALT" sub="Free: 80 → 0" note="Safe (170/200)" tone="fullOk" />
          </svg>
        </div>
      </div>

      <p className="text-[11px] text-text-secondary leading-relaxed">
        Why this matters: greedy processes the largest outage (<span className="font-mono text-text-primary">S2</span>) first and
        picks the highest-headroom receiver (<span className="font-mono text-text-primary">R_BIG</span>), blocking single-homed{' '}
        <span className="font-mono text-text-primary">S1</span>. Joint integer optimization reserves{' '}
        <span className="font-mono text-text-primary">R_BIG</span> for <span className="font-mono text-text-primary">S1</span> and
        splits <span className="font-mono text-text-primary">S2</span> across both neighbors.
      </p>
    </div>
  )
}

function NodeBox({
  x,
  y,
  id,
  sub,
  note,
  tone,
}: {
  x: number
  y: number
  id: string
  sub: string
  note: string
  tone: 'critical' | 'warning' | 'healthy' | 'full' | 'fullOk' | 'idle'
}) {
  const palette = {
    critical: { stroke: '#ef4444', fill: '#1c1015', text: '#fca5a5' },
    warning: { stroke: '#f59e0b', fill: '#1d170c', text: '#fde68a' },
    healthy: { stroke: '#10b981', fill: '#0b1e18', text: '#6ee7b7' },
    full: { stroke: '#f59e0b', fill: '#101827', text: '#fde68a' },
    fullOk: { stroke: '#22d3ee', fill: '#101827', text: '#67e8f9' },
    idle: { stroke: '#364761', fill: '#101827', text: '#a3b1c6' },
  }[tone]

  return (
    <g transform={`translate(${x}, ${y})`}>
      <rect width="88" height="46" rx="6" fill={palette.fill} stroke={palette.stroke} strokeWidth="1.4" />
      <text x="44" y="16" textAnchor="middle" fill="#f1f5f9" fontSize="11" fontFamily="monospace" fontWeight="700">
        {id}
      </text>
      <text x="44" y="29" textAnchor="middle" fill="#a3b1c6" fontSize="8.8" fontFamily="monospace">
        {sub}
      </text>
      <text x="44" y="40" textAnchor="middle" fill={palette.text} fontSize="8.2" fontFamily="sans-serif" fontWeight="600">
        {note}
      </text>
    </g>
  )
}
