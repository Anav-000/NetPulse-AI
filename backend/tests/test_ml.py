"""Comprehensive automated tests for Phase 3 ML anomaly detection & evaluation."""

from pathlib import Path

import numpy as np
import pytest

from app.ml import (
    FEATURE_NAMES,
    FORBIDDEN_FEATURE_NAMES,
    TEST_SEEDS,
    TRAIN_SEEDS,
    VAL_SEEDS,
    HybridAnomalyDetector,
    compute_binary_metrics,
    evaluate_detector_vs_baseline,
    extract_active_feature_vector,
    generate_split_dataset,
    is_heartbeat_unavailable,
    predict_baseline_batch,
)
from app.simulation import SimulationEngine


def _small_splits():
    """Fast deterministic splits for unit tests (disjoint seed discipline intact)."""
    train = generate_split_dataset(
        split_name="train",
        seeds=(101, 102),
        ticks_per_episode=20,
        inject_scenarios=False,
        sample_stride=1,
    )
    val = generate_split_dataset(
        split_name="validation",
        seeds=(201,),
        ticks_per_episode=40,
        inject_scenarios=True,
        sample_stride=1,
    )
    test = generate_split_dataset(
        split_name="test",
        seeds=(301,),
        ticks_per_episode=40,
        inject_scenarios=True,
        sample_stride=1,
    )
    return train, val, test


def test_default_seed_splits_are_pairwise_disjoint() -> None:
    assert set(TRAIN_SEEDS) == {101, 102, 103, 104, 105, 106}
    assert set(VAL_SEEDS) == {201, 202, 203}
    assert set(TEST_SEEDS) == {301, 302, 303, 304, 305}
    assert set(TRAIN_SEEDS).isdisjoint(VAL_SEEDS)
    assert set(TRAIN_SEEDS).isdisjoint(TEST_SEEDS)
    assert set(VAL_SEEDS).isdisjoint(TEST_SEEDS)


def test_feature_allowlist_blocks_all_leakage_fields() -> None:
    assert len(FEATURE_NAMES) == 8
    assert set(FEATURE_NAMES).isdisjoint(FORBIDDEN_FEATURE_NAMES)
    with pytest.raises(ValueError, match="Forbidden leakage"):
        HybridAnomalyDetector(feature_names=("utilization", "scenario_type"))
    with pytest.raises(ValueError, match="Forbidden leakage"):
        HybridAnomalyDetector(feature_names=("utilization", "status"))
    with pytest.raises(ValueError, match="Forbidden leakage"):
        HybridAnomalyDetector(feature_names=("utilization", "tower_id"))


def test_dataset_reproducibility_and_normal_only_training() -> None:
    d1 = generate_split_dataset(
        split_name="train", seeds=(101,), ticks_per_episode=12, inject_scenarios=False
    )
    d2 = generate_split_dataset(
        split_name="train", seeds=(101,), ticks_per_episode=12, inject_scenarios=False
    )
    assert np.array_equal(d1.X_active, d2.X_active)
    assert np.array_equal(d1.y_all, d2.y_all)
    assert d1.positive_samples == 0
    assert d1.outage_samples == 0


def test_missing_telemetry_and_heartbeat_detection() -> None:
    engine = SimulationEngine(seed=42)
    target = "TWR-001"
    # Force all neighbors into outage too so missing-neighbor fallback is tested.
    nbrs = engine.topology.get_tower(target).neighbor_ids
    engine.inject_scenario("multi_tower_failure", target_tower_ids=nbrs, duration_ticks=5)
    snap = engine.step()
    tmap = snap.telemetry_map()

    # Active tower with ALL neighbors offline must still extract finite vector cleanly.
    vec = extract_active_feature_vector(tmap[target], tmap, snap.topology)
    assert vec is not None
    assert np.all(np.isfinite(vec))
    assert vec[-1] == 0.0  # neighbor_avg_latency_delta fallback

    # Outage tower must return None for active ML vector and trigger heartbeat_outage.
    out_tower = tmap[nbrs[0]]
    assert is_heartbeat_unavailable(out_tower) is True
    assert extract_active_feature_vector(out_tower, tmap, snap.topology) is None

    train, _, _ = _small_splits()
    det = HybridAnomalyDetector(n_estimators=50, random_state=42).fit(train.X_active)
    res_out = det.detect_tower(out_tower, tmap, snap.topology)
    assert res_out.is_anomaly is True
    assert res_out.method == "heartbeat_outage"
    assert res_out.anomaly_score is None


def test_train_only_preprocessing_determinism_and_save_load(tmp_path: Path) -> None:
    train, val, test = _small_splits()
    det = HybridAnomalyDetector(n_estimators=60, random_state=42).fit(train.X_active)
    # Verify StandardScaler was fit solely on normal training matrix.
    scaler = det.pipeline.named_steps["scaler"]
    assert np.allclose(scaler.mean_, np.mean(train.X_active, axis=0))

    cal = det.calibrate_threshold(val.X_active, val.y_active, max_fpr=0.05)
    assert np.isfinite(cal.threshold)
    assert det.threshold == cal.threshold

    preds1, scores1 = det.predict_active_matrix(test.X_active)
    preds2, scores2 = det.predict_active_matrix(test.X_active)
    assert np.array_equal(preds1, preds2)
    assert np.array_equal(scores1, scores2)
    assert np.all(np.isfinite(scores1))

    # Save & reload equivalence via joblib.
    artifact_path = tmp_path / "detector.joblib"
    det.save(artifact_path, extra_metadata={"train_seeds": [101, 102]})
    loaded = HybridAnomalyDetector.load(artifact_path)
    preds_l, scores_l = loaded.predict_active_matrix(test.X_active)
    assert np.array_equal(preds1, preds_l)
    assert np.array_equal(scores1, scores_l)
    assert loaded.threshold == det.threshold
    assert loaded.metadata["feature_names"] == list(FEATURE_NAMES)


def test_evaluation_and_baseline_comparison_consistency() -> None:
    train, val, test = _small_splits()
    det = HybridAnomalyDetector(n_estimators=50, random_state=42).fit(train.X_active)
    det.calibrate_threshold(val.X_active, val.y_active, max_fpr=0.05)

    ev = evaluate_detector_vs_baseline(det, test)
    assert ev["split_name"] == "test"
    e2e = ev["end_to_end"]
    act = ev["active_towers_only"]

    assert e2e["isolation_forest_hybrid"]["total_samples"] == test.total_samples
    assert e2e["threshold_baseline"]["total_samples"] == test.total_samples
    assert act["isolation_forest"]["total_samples"] == test.active_samples
    assert act["threshold_baseline"]["total_samples"] == test.active_samples
    assert act["isolation_forest"]["total_samples"] < e2e["isolation_forest_hybrid"]["total_samples"]

    # Confirm confusion matrix counts sum to total samples.
    cm = act["isolation_forest"]["confusion_matrix"]
    assert sum(sum(row) for row in cm) == test.active_samples

    # Confirm baseline helper flags outages deterministically via heartbeat_outage.
    b_preds, _, b_methods = predict_baseline_batch(test.meta)
    for m, p, method in zip(test.meta, b_preds, b_methods):
        if m.heartbeat_unavailable:
            assert p is True
            assert method == "heartbeat_outage"


def test_binary_metric_calculation_exactness() -> None:
    y_true = np.array([0, 0, 0, 1, 1, 1])
    y_pred = np.array([0, 1, 0, 1, 1, 0])
    y_score = np.array([0.1, 0.7, 0.2, 0.9, 0.8, 0.4])
    m = compute_binary_metrics(y_true, y_pred, y_score=y_score)
    assert m["confusion_matrix"] == [[2, 1], [1, 2]]
    assert m["precision"] == round(2 / 3, 4)
    assert m["recall"] == round(2 / 3, 4)
    assert m["f1_score"] == round(2 / 3, 4)
    assert m["false_positive_rate"] == round(1 / 3, 4)
    assert m["specificity"] == round(2 / 3, 4)
    assert m["roc_auc"] is not None and 0.0 <= m["roc_auc"] <= 1.0
    assert m["pr_auc"] is not None and 0.0 <= m["pr_auc"] <= 1.0


def test_load_missing_artifact_raises_clear_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        HybridAnomalyDetector.load(tmp_path / "does_not_exist.joblib")
