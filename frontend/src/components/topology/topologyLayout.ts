import type { TowerStatus, TowerTelemetry, ZoneId } from '../../types/api'

export const TOWER_NODE_WIDTH = 136
export const TOWER_NODE_HEIGHT = 76
export const NODE_MIN_DX = 160
export const NODE_MIN_DY = 98

export interface Point2D {
  x: number
  y: number
}

export interface ZoneHull {
  zone: ZoneId
  pathD: string
  labelX: number
  labelY: number
  towerCount: number
}

export interface TopologyFilterState {
  search: string
  zone: ZoneId | 'all'
  status: TowerStatus | 'all'
}

/**
 * Deterministic collision-free spacing pass preserving synthetic metro
 * coordinate ordering while eliminating card overlaps in dense clusters.
 * Computes positions strictly from static topology coordinates (never per tick).
 */
export function spreadOverlappingPositions(
  towers: Pick<TowerTelemetry, 'tower_id' | 'x' | 'y'>[],
): Map<string, Point2D> {
  const pos = towers.map((t) => ({
    id: t.tower_id,
    x: t.x * 1.56,
    y: t.y * 1.38,
  }))

  for (let iter = 0; iter < 80; iter++) {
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

/** Counts axis-aligned bounding-box overlaps for automated regression checks. */
export function countNodeOverlaps(
  positions: Map<string, Point2D>,
  width = TOWER_NODE_WIDTH,
  height = TOWER_NODE_HEIGHT,
): number {
  const entries = Array.from(positions.values())
  let overlaps = 0
  for (let i = 0; i < entries.length; i++) {
    for (let j = i + 1; j < entries.length; j++) {
      const a = entries[i]!
      const b = entries[j]!
      if (Math.abs(b.x - a.x) < width && Math.abs(b.y - a.y) < height) {
        overlaps += 1
      }
    }
  }
  return overlaps
}

function cross(o: Point2D, a: Point2D, b: Point2D): number {
  return (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)
}

/** Andrew's monotone chain convex hull (returns vertices in CCW order). */
function convexHull(points: Point2D[]): Point2D[] {
  if (points.length <= 2) return points
  const sorted = [...points].sort((a, b) => (a.x === b.x ? a.y - b.y : a.x - b.x))
  const lower: Point2D[] = []
  for (const p of sorted) {
    while (lower.length >= 2 && cross(lower[lower.length - 2]!, lower[lower.length - 1]!, p) <= 0) {
      lower.pop()
    }
    lower.push(p)
  }
  const upper: Point2D[] = []
  for (let i = sorted.length - 1; i >= 0; i--) {
    const p = sorted[i]!
    while (upper.length >= 2 && cross(upper[upper.length - 2]!, upper[upper.length - 1]!, p) <= 0) {
      upper.pop()
    }
    upper.push(p)
  }
  lower.pop()
  upper.pop()
  return [...lower, ...upper]
}

/** Smooth closed quadratic Bezier SVG path around convex hull vertices. */
function buildSmoothClosedPath(pts: Point2D[]): string {
  if (pts.length === 0) return ''
  if (pts.length < 3) {
    const p = pts[0]!
    return `M${p.x - 16},${p.y} A16,16 0 1,0 ${p.x + 16},${p.y} A16,16 0 1,0 ${p.x - 16},${p.y} Z`
  }
  const mid = (a: Point2D, b: Point2D): Point2D => ({
    x: (a.x + b.x) / 2,
    y: (a.y + b.y) / 2,
  })
  const start = mid(pts[pts.length - 1]!, pts[0]!)
  const cmds: string[] = [`M${start.x.toFixed(1)},${start.y.toFixed(1)}`]
  for (let i = 0; i < pts.length; i++) {
    const cur = pts[i]!
    const next = pts[(i + 1) % pts.length]!
    const m = mid(cur, next)
    cmds.push(`Q${cur.x.toFixed(1)},${cur.y.toFixed(1)} ${m.x.toFixed(1)},${m.y.toFixed(1)}`)
  }
  cmds.push('Z')
  return cmds.join(' ')
}

/**
 * Generates soft translucent zone hulls around each synthetic metro zone
 * using node center coordinates + corner offsets so cards sit cleanly inside.
 */
export function computeZoneHulls(
  towers: Pick<TowerTelemetry, 'tower_id' | 'zone'>[],
  positions: Map<string, Point2D>,
): ZoneHull[] {
  const grouped = new Map<ZoneId, Point2D[]>()
  const counts = new Map<ZoneId, number>()
  const padX = 24
  const padY = 22

  for (const t of towers) {
    const p = positions.get(t.tower_id)
    if (!p) continue
    counts.set(t.zone, (counts.get(t.zone) ?? 0) + 1)
    const bucket = grouped.get(t.zone) ?? []
    // Add the 4 padded corners of each node card so the hull tightly wraps every card.
    bucket.push(
      { x: p.x - padX, y: p.y - padY },
      { x: p.x + TOWER_NODE_WIDTH + padX, y: p.y - padY },
      { x: p.x + TOWER_NODE_WIDTH + padX, y: p.y + TOWER_NODE_HEIGHT + padY },
      { x: p.x - padX, y: p.y + TOWER_NODE_HEIGHT + padY },
    )
    grouped.set(t.zone, bucket)
  }

  const hulls: ZoneHull[] = []
  for (const [zone, cornerPts] of grouped.entries()) {
    const hull = convexHull(cornerPts)
    const minY = Math.min(...cornerPts.map((p) => p.y))
    const avgX = cornerPts.reduce((acc, p) => acc + p.x, 0) / cornerPts.length
    hulls.push({
      zone,
      pathD: buildSmoothClosedPath(hull),
      labelX: Math.round(avgX),
      labelY: Math.round(minY - 8),
      towerCount: counts.get(zone) ?? 0,
    })
  }
  return hulls
}

/**
 * Pure tower filtering helper shared by NetworkTopologyGraph and unit tests.
 * Keeps unmatched nodes visible in dimmed state rather than deleting topology edges.
 */
export function filterTowerIds(
  towers: Pick<TowerTelemetry, 'tower_id' | 'name' | 'zone' | 'status'>[],
  filters: TopologyFilterState,
): { matchedIds: Set<string>; hasActiveFilters: boolean } {
  const q = filters.search.trim().toLowerCase()
  const hasActiveFilters =
    q.length > 0 || filters.zone !== 'all' || filters.status !== 'all'

  const matchedIds = new Set<string>()
  for (const t of towers) {
    if (filters.zone !== 'all' && t.zone !== filters.zone) continue
    if (filters.status !== 'all' && t.status !== filters.status) continue
    if (q.length > 0) {
      const hay = `${t.tower_id} ${t.name} ${t.zone}`.toLowerCase()
      if (!hay.includes(q)) continue
    }
    matchedIds.add(t.tower_id)
  }
  return { matchedIds, hasActiveFilters }
}
