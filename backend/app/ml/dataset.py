"""Reproducible episode-based dataset generator for ML anomaly detection.

Split discipline (pairwise disjoint simulation seeds — zero row-level leakage):
  - Training:   seeds 101–106 (pure normal telemetry; zero injected scenarios)
  - Validation: seeds 201–203 (normal + all 6 scenarios across low/med/high severity)
  - Test:       seeds 301–305 (held-out; normal + all 6 scenarios)

Ground-truth labeling policy:
  - A tower-tick sample has `is_anomalous = True` iff at least one injected
    scenario is active on that tower at that tick (`TowerGroundTruth.is_anomalous`).
  - Overlapping scenarios resolve `primary_scenario_type` via `SCENARIO_PRECEDENCE`.
  - Recovery ticks after scenario expiration are labeled `is_anomalous = False`.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.ml.features import (
    FEATURE_NAMES,
    RAW_THROUGHPUT_FEATURE_NAMES,
    extract_active_feature_vector,
    is_heartbeat_unavailable,
)
from app.simulation import (
    ALL_SCENARIO_TYPES,
    ScenarioType,
    SimulationEngine,
    default_targets_for_scenario,
)

TRAIN_SEEDS: tuple[int, ...] = (101, 102, 103, 104, 105, 106)
VAL_SEEDS: tuple[int, ...] = (201, 202, 203)
TEST_SEEDS: tuple[int, ...] = (301, 302, 303, 304, 305)

DEFAULT_TRAIN_TICKS = 144   # 144 sampled ticks (stride 2 over 288 = full 24h cycle)
DEFAULT_EVAL_TICKS = 180    # 15 synthetic hours per eval episode


@dataclass(frozen=True)
class TowerSampleMeta:
    """Observable + split metadata for tracking rows (NEVER fed to model)."""

    episode_seed: int
    tick: int
    tower_id: str
    zone: str
    utilization: float
    offered_load_ratio: float
    latency_ms: float | None
    packet_loss_pct: float | None
    signal_strength_dbm: float | None
    backhaul_utilization: float | None
    tower_availability: float
    heartbeat_unavailable: bool


@dataclass(frozen=True)
class SampleLabel:
    """Ground-truth label kept strictly separate from ML model inputs."""

    is_anomalous: bool
    primary_scenario_type: ScenarioType | None
    active_scenario_types: tuple[ScenarioType, ...]
    max_severity: float


@dataclass(frozen=True)
class EpisodeDataset:
    """Dataset container holding separated features, metadata, and ground-truth labels."""

    split_name: str
    seeds: tuple[int, ...]
    feature_names: tuple[str, ...]
    meta: tuple[TowerSampleMeta, ...]
    labels: tuple[SampleLabel, ...]
    active_indices: np.ndarray        # indices of rows with valid active KPIs
    X_active: np.ndarray              # shape (n_active, n_features)
    y_active: np.ndarray              # shape (n_active,), int {0, 1}
    y_all: np.ndarray                 # shape (n_total,), int {0, 1}

    @property
    def total_samples(self) -> int:
        return len(self.meta)

    @property
    def active_samples(self) -> int:
        return int(len(self.active_indices))

    @property
    def outage_samples(self) -> int:
        return int(self.total_samples - self.active_samples)

    @property
    def positive_samples(self) -> int:
        return int(np.sum(self.y_all))

    @property
    def negative_samples(self) -> int:
        return int(self.total_samples - self.positive_samples)

    @property
    def active_positive_samples(self) -> int:
        return int(np.sum(self.y_active))

    @property
    def active_negative_samples(self) -> int:
        return int(self.active_samples - self.active_positive_samples)


def severity_bucket(severity: float) -> str:
    """Bucket fault severity into low / medium / high for breakdown reporting."""
    if severity < 0.45:
        return "low"
    if severity < 0.75:
        return "medium"
    return "high"


def _schedule_eval_scenarios(
    engine: SimulationEngine,
    episode_seed: int,
    total_ticks: int,
) -> None:
    """Deterministically schedule all 6 scenarios across varied times, targets, and severities.

    Uses a dedicated local RNG derived strictly from `episode_seed` so scheduling
    is reproducible and never affects simulation telemetry randomness.
    """
    rng = np.random.default_rng(np.random.SeedSequence([episode_seed, 900]))
    tower_ids = [t.tower_id for t in engine.topology.towers]

    # Ensure every scenario type appears at least twice per episode across severities.
    severities_cycle = (0.35, 0.60, 0.88)
    slot_width = max(16, (total_ticks - 24) // (len(ALL_SCENARIO_TYPES) * 2))

    slot_idx = 0
    for round_idx in range(2):
        order = list(ALL_SCENARIO_TYPES)
        rng.shuffle(order)
        for stype in order:
            start = 12 + slot_idx * slot_width + int(rng.integers(0, max(1, slot_width // 3)))
            if start >= total_ticks - 6:
                start = max(10, total_ticks - 12)
            duration = int(rng.integers(5, 11))
            # Assign varied low/medium/high severities deterministically.
            sev_base = severities_cycle[(slot_idx + round_idx + episode_seed) % 3]
            severity = round(float(np.clip(sev_base + rng.uniform(-0.05, 0.08), 0.25, 0.98)), 2)

            if stype == "multi_tower_failure":
                anchor_idx = int(rng.integers(0, len(tower_ids)))
                anchor = engine.topology.towers[anchor_idx]
                nbr = anchor.neighbors[int(rng.integers(0, len(anchor.neighbors)))].neighbor_id
                targets: tuple[str, ...] = (anchor.tower_id, nbr)
            elif round_idx == 0:
                targets = default_targets_for_scenario(engine.topology, stype)
            else:
                k = 2 if stype in ("congestion", "backhaul_degradation") else 1
                chosen = rng.choice(tower_ids, size=k, replace=False)
                targets = tuple(sorted(str(x) for x in chosen))

            engine.inject_scenario(
                stype,
                target_tower_ids=targets,
                severity=severity,
                start_tick=start,
                duration_ticks=duration,
            )
            slot_idx += 1

    # Add one deliberate overlapping pair (congestion + interference) on a later tick.
    overlap_start = min(total_ticks - 14, max(20, int(total_ticks * 0.65)))
    overlap_target = tower_ids[int(rng.integers(0, len(tower_ids)))]
    engine.inject_scenario(
        "congestion",
        target_tower_ids=(overlap_target,),
        severity=0.72,
        start_tick=overlap_start,
        duration_ticks=8,
    )
    engine.inject_scenario(
        "signal_interference",
        target_tower_ids=(overlap_target,),
        severity=0.68,
        start_tick=overlap_start + 2,
        duration_ticks=6,
    )


def generate_split_dataset(
    *,
    split_name: str,
    seeds: tuple[int, ...],
    ticks_per_episode: int,
    inject_scenarios: bool,
    sample_stride: int = 1,
    normalize_throughput: bool = True,
) -> EpisodeDataset:
    """Generate a reproducible episode-based dataset across `seeds`."""
    feature_names = (
        FEATURE_NAMES if normalize_throughput else RAW_THROUGHPUT_FEATURE_NAMES
    )
    meta_rows: list[TowerSampleMeta] = []
    label_rows: list[SampleLabel] = []
    active_indices: list[int] = []
    active_vectors: list[np.ndarray] = []
    y_active_list: list[int] = []
    y_all_list: list[int] = []

    row_idx = 0
    for seed in seeds:
        engine = SimulationEngine(seed=seed)
        if inject_scenarios:
            _schedule_eval_scenarios(engine, seed, ticks_per_episode * sample_stride)

        total_steps = ticks_per_episode * sample_stride
        for step_num in range(1, total_steps + 1):
            snap = engine.step()
            if (step_num - 1) % sample_stride != 0:
                continue

            tmap = snap.telemetry_map()
            gt_map = engine.get_ground_truth_labels()
            for tel in snap.telemetry:
                gt = gt_map[tel.tower_id]
                unavail = is_heartbeat_unavailable(tel)
                meta_rows.append(
                    TowerSampleMeta(
                        episode_seed=seed,
                        tick=snap.tick,
                        tower_id=tel.tower_id,
                        zone=tel.zone,
                        utilization=tel.utilization,
                        offered_load_ratio=tel.offered_load_ratio,
                        latency_ms=tel.latency_ms,
                        packet_loss_pct=tel.packet_loss_pct,
                        signal_strength_dbm=tel.signal_strength_dbm,
                        backhaul_utilization=tel.backhaul_utilization,
                        tower_availability=tel.tower_availability,
                        heartbeat_unavailable=unavail,
                    )
                )
                label_rows.append(
                    SampleLabel(
                        is_anomalous=gt.is_anomalous,
                        primary_scenario_type=gt.primary_scenario_type,
                        active_scenario_types=gt.active_scenario_types,
                        max_severity=gt.max_severity,
                    )
                )
                y_val = 1 if gt.is_anomalous else 0
                y_all_list.append(y_val)

                if not unavail:
                    vec = extract_active_feature_vector(
                        tel,
                        tmap,
                        snap.topology,
                        normalize_throughput=normalize_throughput,
                    )
                    if vec is not None:
                        active_indices.append(row_idx)
                        active_vectors.append(vec)
                        y_active_list.append(y_val)
                row_idx += 1

    X_active = (
        np.vstack(active_vectors)
        if active_vectors
        else np.empty((0, len(feature_names)), dtype=np.float64)
    )
    return EpisodeDataset(
        split_name=split_name,
        seeds=seeds,
        feature_names=feature_names,
        meta=tuple(meta_rows),
        labels=tuple(label_rows),
        active_indices=np.array(active_indices, dtype=np.int64),
        X_active=X_active,
        y_active=np.array(y_active_list, dtype=np.int64),
        y_all=np.array(y_all_list, dtype=np.int64),
    )


def build_default_splits(
    *,
    normalize_throughput: bool = True,
) -> tuple[EpisodeDataset, EpisodeDataset, EpisodeDataset]:
    """Generate the approved disjoint train (101–106), val (201–203), test (301–305)."""
    assert set(TRAIN_SEEDS).isdisjoint(VAL_SEEDS)
    assert set(TRAIN_SEEDS).isdisjoint(TEST_SEEDS)
    assert set(VAL_SEEDS).isdisjoint(TEST_SEEDS)

    train_ds = generate_split_dataset(
        split_name="train",
        seeds=TRAIN_SEEDS,
        ticks_per_episode=DEFAULT_TRAIN_TICKS,
        inject_scenarios=False,
        sample_stride=2,  # 144 samples spanning full 288-tick (24h) diurnal cycle
        normalize_throughput=normalize_throughput,
    )
    val_ds = generate_split_dataset(
        split_name="validation",
        seeds=VAL_SEEDS,
        ticks_per_episode=DEFAULT_EVAL_TICKS,
        inject_scenarios=True,
        sample_stride=1,
        normalize_throughput=normalize_throughput,
    )
    test_ds = generate_split_dataset(
        split_name="test",
        seeds=TEST_SEEDS,
        ticks_per_episode=DEFAULT_EVAL_TICKS,
        inject_scenarios=True,
        sample_stride=1,
        normalize_throughput=normalize_throughput,
    )
    return train_ds, val_ds, test_ds
