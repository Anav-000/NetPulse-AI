import { describe, expect, it } from 'vitest'
import type { TowerTelemetry, ZoneId } from '../../types/api'
import {
  TOWER_NODE_HEIGHT,
  TOWER_NODE_WIDTH,
  computeZoneHulls,
  countNodeOverlaps,
  filterTowerIds,
  spreadOverlappingPositions,
} from './topologyLayout'

function makeTower(
  id: string,
  name: string,
  zone: ZoneId,
  x: number,
  y: number,
  status: TowerTelemetry['status'] = 'operational',
): Pick<TowerTelemetry, 'tower_id' | 'name' | 'zone' | 'x' | 'y' | 'status'> {
  return { tower_id: id, name, zone, x, y, status }
}

describe('topologyLayout spacing and zone hulls', () => {
  it('eliminates node overlaps even in densely clustered 30-tower layouts', () => {
    const zones: ZoneId[] = [
      'core_cbd',
      'tech_corridor',
      'dense_residential',
      'transit_ring',
      'suburban_edge',
    ]
    const towers = Array.from({ length: 30 }, (_, i) => {
      const z = zones[i % 5]!
      // Pack 6 towers per zone tightly near overlapping coordinates.
      return makeTower(
        `TWR-${String(i + 1).padStart(3, '0')}`,
        `Site ${i + 1}`,
        z,
        (i % 5) * 90 + (i % 3) * 8,
        Math.floor(i / 5) * 20,
      )
    })

    const positions = spreadOverlappingPositions(towers)
    expect(positions.size).toBe(30)
    expect(countNodeOverlaps(positions, TOWER_NODE_WIDTH, TOWER_NODE_HEIGHT)).toBe(0)

    // Determinism check: identical coordinates produce identical layout.
    const repeat = spreadOverlappingPositions(towers)
    for (const [id, p] of positions.entries()) {
      expect(repeat.get(id)).toEqual(p)
    }

    // Zone hulls cover all 5 zones with non-empty SVG paths and labels above top card.
    const hulls = computeZoneHulls(towers, positions)
    expect(hulls).toHaveLength(5)
    for (const h of hulls) {
      expect(h.pathD.startsWith('M')).toBe(true)
      expect(h.pathD.endsWith('Z')).toBe(true)
      expect(h.towerCount).toBe(6)
      const zoneMinY = Math.min(
        ...towers
          .filter((t) => t.zone === h.zone)
          .map((t) => positions.get(t.tower_id)!.y),
      )
      expect(h.labelY).toBeLessThan(zoneMinY)
    }
  })

  it('filters towers by search, zone, status, and combined criteria', () => {
    const sample = [
      makeTower('TWR-001', 'Central Hub', 'core_cbd', 100, 100, 'outage'),
      makeTower('TWR-002', 'CBD North', 'core_cbd', 160, 100, 'operational'),
      makeTower('TWR-010', 'Tech Gate', 'tech_corridor', 300, 100, 'congested'),
      makeTower('TWR-020', 'Transit West', 'transit_ring', 200, 260, 'degraded'),
    ]

    const all = filterTowerIds(sample, { search: '', zone: 'all', status: 'all' })
    expect(all.hasActiveFilters).toBe(false)
    expect(all.matchedIds.size).toBe(4)

    const bySearch = filterTowerIds(sample, { search: 'central', zone: 'all', status: 'all' })
    expect(bySearch.hasActiveFilters).toBe(true)
    expect(Array.from(bySearch.matchedIds)).toEqual(['TWR-001'])

    const byZone = filterTowerIds(sample, { search: '', zone: 'core_cbd', status: 'all' })
    expect(Array.from(byZone.matchedIds).sort()).toEqual(['TWR-001', 'TWR-002'])

    const byStatus = filterTowerIds(sample, { search: '', zone: 'all', status: 'outage' })
    expect(Array.from(byStatus.matchedIds)).toEqual(['TWR-001'])

    const combined = filterTowerIds(sample, {
      search: 'twr-0',
      zone: 'core_cbd',
      status: 'operational',
    })
    expect(Array.from(combined.matchedIds)).toEqual(['TWR-002'])

    const noMatch = filterTowerIds(sample, {
      search: 'nonexistent',
      zone: 'all',
      status: 'all',
    })
    expect(noMatch.matchedIds.size).toBe(0)
  })
})
