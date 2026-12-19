"""Deterministic 30-tower synthetic telecom topology generator.

Produces a connected, symmetric, loop-free graph of 30 towers across 5 stylized
metropolitan zones using Haversine distances. Coordinates are purely synthetic
and do not correspond to any real carrier sites.
"""

from __future__ import annotations

from collections import deque
import math

import numpy as np

from app.simulation.models import (
    ALL_ZONES,
    NeighborLink,
    NetworkTopology,
    TowerSpec,
    ZoneId,
)

TOTAL_TOWERS = 30
EARTH_RADIUS_KM = 6371.0

# Zone distribution sums exactly to 30 towers.
ZONE_PROFILES: dict[ZoneId, dict[str, object]] = {
    "core_cbd": {
        "count": 6,
        "prefix": "CBD",
        "center_lat": 28.6139,
        "center_lon": 77.2090,
        "spread_lat": 0.018,
        "spread_lon": 0.022,
        "cap_range": (1200, 1500),
        "radio_mbps_range": (1100.0, 1400.0),
        "base_lat_range": (14.0, 19.0),
        "base_rsrp_range": (-78.0, -71.0),
        "phase_rad": -1.0,
        "baseline_load": 0.62,
        "target_degree": 4,
    },
    "tech_corridor": {
        "count": 6,
        "prefix": "TEC",
        "center_lat": 28.5650,
        "center_lon": 77.2580,
        "spread_lat": 0.022,
        "spread_lon": 0.026,
        "cap_range": (1100, 1400),
        "radio_mbps_range": (1050.0, 1350.0),
        "base_lat_range": (15.0, 20.0),
        "base_rsrp_range": (-79.0, -72.0),
        "phase_rad": -1.4,
        "baseline_load": 0.59,
        "target_degree": 4,
    },
    "dense_residential": {
        "count": 7,
        "prefix": "RES",
        "center_lat": 28.6420,
        "center_lon": 77.1520,
        "spread_lat": 0.026,
        "spread_lon": 0.028,
        "cap_range": (900, 1200),
        "radio_mbps_range": (820.0, 1080.0),
        "base_lat_range": (17.0, 23.0),
        "base_rsrp_range": (-82.0, -75.0),
        "phase_rad": -2.4,
        "baseline_load": 0.56,
        "target_degree": 3,
    },
    "transit_ring": {
        "count": 6,
        "prefix": "TRN",
        "center_lat": 28.6050,
        "center_lon": 77.1950,
        "spread_lat": 0.052,
        "spread_lon": 0.058,
        "cap_range": (800, 1100),
        "radio_mbps_range": (780.0, 1020.0),
        "base_lat_range": (16.0, 22.0),
        "base_rsrp_range": (-81.0, -74.0),
        "phase_rad": -0.6,
        "baseline_load": 0.55,
        "target_degree": 3,
    },
    "suburban_edge": {
        "count": 5,
        "prefix": "SUB",
        "center_lat": 28.6780,
        "center_lon": 77.2780,
        "spread_lat": 0.032,
        "spread_lon": 0.036,
        "cap_range": (500, 750),
        "radio_mbps_range": (480.0, 680.0),
        "base_lat_range": (20.0, 26.0),
        "base_rsrp_range": (-85.0, -78.0),
        "phase_rad": -2.0,
        "baseline_load": 0.50,
        "target_degree": 2,
    },
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle Haversine distance in kilometers."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def _is_connected(ids: list[str], adj: dict[str, set[str]]) -> bool:
    if not ids:
        return True
    visited: set[str] = {ids[0]}
    queue: deque[str] = deque([ids[0]])
    while queue:
        node = queue.popleft()
        for nbr in adj[node]:
            if nbr not in visited:
                visited.add(nbr)
                queue.append(nbr)
    return len(visited) == len(ids)


def _connected_components(ids: list[str], adj: dict[str, set[str]]) -> list[list[str]]:
    visited: set[str] = set()
    components: list[list[str]] = []
    for start in ids:
        if start in visited:
            continue
        comp: list[str] = []
        queue: deque[str] = deque([start])
        visited.add(start)
        while queue:
            node = queue.popleft()
            comp.append(node)
            for nbr in sorted(adj[node]):
                if nbr not in visited:
                    visited.add(nbr)
                    queue.append(nbr)
        components.append(comp)
    return components


def build_topology(seed: int) -> NetworkTopology:
    """Generate a deterministic, connected 30-tower metro topology for `seed`."""
    rng = np.random.default_rng(np.random.SeedSequence([seed, 1]))

    raw_nodes: list[dict[str, object]] = []
    idx = 1

    for zone in ALL_ZONES:
        profile = ZONE_PROFILES[zone]
        count = int(profile["count"])  # type: ignore[arg-type]
        prefix = str(profile["prefix"])
        center_lat = float(profile["center_lat"])  # type: ignore[arg-type]
        center_lon = float(profile["center_lon"])  # type: ignore[arg-type]
        spread_lat = float(profile["spread_lat"])  # type: ignore[arg-type]
        spread_lon = float(profile["spread_lon"])  # type: ignore[arg-type]
        cap_low, cap_high = profile["cap_range"]  # type: ignore[misc]
        rad_low, rad_high = profile["radio_mbps_range"]  # type: ignore[misc]
        lat_low, lat_high = profile["base_lat_range"]  # type: ignore[misc]
        rsrp_low, rsrp_high = profile["base_rsrp_range"]  # type: ignore[misc]
        phase_base = float(profile["phase_rad"])  # type: ignore[arg-type]
        load_base = float(profile["baseline_load"])  # type: ignore[arg-type]
        target_deg = int(profile["target_degree"])  # type: ignore[arg-type]

        for j in range(count):
            # Place nodes around zone centroid with deterministic jitter.
            angle = (2.0 * math.pi * j / max(1, count)) + float(
                rng.uniform(-0.35, 0.35)
            )
            radius = float(rng.uniform(0.35, 1.0)) if zone != "transit_ring" else float(rng.uniform(0.82, 1.08))
            lat = round(center_lat + radius * spread_lat * math.sin(angle), 5)
            lon = round(center_lon + radius * spread_lon * math.cos(angle), 5)
            max_cap = int(rng.integers(cap_low, cap_high + 1))
            radio_cap = round(float(rng.uniform(rad_low, rad_high)), 1)
            backhaul_cap = round(radio_cap * float(rng.uniform(1.15, 1.35)), 1)

            raw_nodes.append(
                {
                    "tower_id": f"TWR-{idx:03d}",
                    "name": f"{prefix}-{j + 1:02d}",
                    "zone": zone,
                    "lat": lat,
                    "lon": lon,
                    "max_capacity_users": max_cap,
                    "radio_capacity_mbps": radio_cap,
                    "backhaul_capacity_mbps": backhaul_cap,
                    "base_latency_ms": round(float(rng.uniform(lat_low, lat_high)), 2),
                    "base_rsrp_dbm": round(float(rng.uniform(rsrp_low, rsrp_high)), 2),
                    "diurnal_phase_rad": round(
                        phase_base + float(rng.uniform(-0.22, 0.22)), 3
                    ),
                    "baseline_load_ratio": round(
                        load_base + float(rng.uniform(-0.04, 0.04)), 3
                    ),
                    "target_degree": target_deg,
                }
            )
            idx += 1

    assert len(raw_nodes) == TOTAL_TOWERS

    # Project synthetic lat/lon onto a clean 2D layout coordinate system (px) for React Flow.
    lats = [float(n["lat"]) for n in raw_nodes]  # type: ignore[arg-type]
    lons = [float(n["lon"]) for n in raw_nodes]  # type: ignore[arg-type]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)
    lat_span = max(max_lat - min_lat, 1e-6)
    lon_span = max(max_lon - min_lon, 1e-6)

    for n in raw_nodes:
        nx = (float(n["lon"]) - min_lon) / lon_span  # type: ignore[arg-type]
        ny = 1.0 - ((float(n["lat"]) - min_lat) / lat_span)  # type: ignore[arg-type]
        n["x"] = round(80.0 + nx * 920.0, 1)
        n["y"] = round(70.0 + ny * 560.0, 1)

    # Precompute pairwise Haversine distances.
    ids = [str(n["tower_id"]) for n in raw_nodes]
    node_by_id = {str(n["tower_id"]): n for n in raw_nodes}
    dist_matrix: dict[tuple[str, str], float] = {}
    for i in range(len(ids)):
        ni = raw_nodes[i]
        for j in range(i + 1, len(ids)):
            nj = raw_nodes[j]
            d = round(
                max(
                    0.25,
                    haversine_km(
                        float(ni["lat"]),  # type: ignore[arg-type]
                        float(ni["lon"]),  # type: ignore[arg-type]
                        float(nj["lat"]),  # type: ignore[arg-type]
                        float(nj["lon"]),  # type: ignore[arg-type]
                    ),
                ),
                3,
            )
            u, v = ids[i], ids[j]
            dist_matrix[(u, v)] = d
            dist_matrix[(v, u)] = d

    # Build symmetric adjacency based on nearest geographic neighbors.
    adj: dict[str, set[str]] = {tid: set() for tid in ids}
    for tid in ids:
        target_deg = int(node_by_id[tid]["target_degree"])  # type: ignore[arg-type]
        candidates = sorted(
            (other for other in ids if other != tid),
            key=lambda other: (dist_matrix[(tid, other)], other),
        )
        added = 0
        for other in candidates:
            if len(adj[tid]) >= target_deg:
                break
            if other in adj[tid]:
                continue
            adj[tid].add(other)
            adj[other].add(tid)
            added += 1
        # Keep sparse suburban towers slightly constrained to model real edge capacity limits.
        _ = added

    # Guarantee single connected component by bridging closest cross-component pairs.
    while not _is_connected(ids, adj):
        comps = _connected_components(ids, adj)
        base_comp = comps[0]
        best_pair: tuple[str, str] | None = None
        best_dist = float("inf")
        for other_comp in comps[1:]:
            for u in base_comp:
                for v in other_comp:
                    d = dist_matrix[(u, v)]
                    if d < best_dist:
                        best_dist = d
                        best_pair = (u, v)
        assert best_pair is not None
        adj[best_pair[0]].add(best_pair[1])
        adj[best_pair[1]].add(best_pair[0])

    # Build canonical edge tuple list (u < v) with zero duplicates or self-loops.
    edge_set: set[tuple[str, str]] = set()
    for u, nbrs in adj.items():
        for v in nbrs:
            if u == v:
                continue
            edge_set.add((u, v) if u < v else (v, u))
    edges = tuple(
        (u, v, dist_matrix[(u, v)]) for u, v in sorted(edge_set)
    )

    towers: list[TowerSpec] = []
    for n in raw_nodes:
        tid = str(n["tower_id"])
        links = tuple(
            NeighborLink(
                neighbor_id=nbr,
                distance_km=dist_matrix[(tid, nbr)],
                handover_permitted=True,
            )
            for nbr in sorted(adj[tid])
        )
        towers.append(
            TowerSpec(
                tower_id=tid,
                name=str(n["name"]),
                zone=n["zone"],  # type: ignore[arg-type]
                lat=float(n["lat"]),  # type: ignore[arg-type]
                lon=float(n["lon"]),  # type: ignore[arg-type]
                x=float(n["x"]),  # type: ignore[arg-type]
                y=float(n["y"]),  # type: ignore[arg-type]
                max_capacity_users=int(n["max_capacity_users"]),  # type: ignore[arg-type]
                radio_capacity_mbps=float(n["radio_capacity_mbps"]),  # type: ignore[arg-type]
                backhaul_capacity_mbps=float(n["backhaul_capacity_mbps"]),  # type: ignore[arg-type]
                base_latency_ms=float(n["base_latency_ms"]),  # type: ignore[arg-type]
                base_rsrp_dbm=float(n["base_rsrp_dbm"]),  # type: ignore[arg-type]
                diurnal_phase_rad=float(n["diurnal_phase_rad"]),  # type: ignore[arg-type]
                baseline_load_ratio=float(n["baseline_load_ratio"]),  # type: ignore[arg-type]
                neighbors=links,
            )
        )

    return NetworkTopology(seed=seed, towers=tuple(towers), edges=edges)
