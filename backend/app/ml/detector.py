"""Hybrid anomaly detector combining deterministic heartbeat checks with Isolation Forest.

Score direction convention (used everywhere in API, UI, and reports):
  `anomaly_score = -pipeline.decision_function(X)`
  Higher score == MORE anomalous.

Two explicit detection methods are returned on every prediction:
  - `"heartbeat_outage"`: deterministic check when tower availability is 0 or active KPIs are missing.
  - `"isolation_forest"`: `StandardScaler` + `IsolationForest` score >= calibrated validation threshold.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
import platform

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import IsolationForest
from sklearn.metrics import f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.features import (
    FEATURE_NAMES,
    FORBIDDEN_FEATURE_NAMES,
    extract_active_feature_vector,
    is_heartbeat_unavailable,
)
from app.simulation.models import NetworkTopology, TowerTelemetry

DetectionMethod = Literal["heartbeat_outage", "isolation_forest"]


@dataclass(frozen=True)
class DetectionResult:
    """Typed prediction for a single tower telemetry observation."""

    tower_id: str
    is_anomaly: bool
    anomaly_score: float | None
    threshold: float | None
    method: DetectionMethod
    reason: str


@dataclass(frozen=True)
class CalibrationResult:
    """Summary of validation-only threshold selection."""

    threshold: float
    validation_f1: float
    validation_precision: float
    validation_recall: float
    validation_fpr: float
    max_fpr_constraint: float
    constraint_satisfied: bool
    candidates_evaluated: int


def _validate_feature_schema(feature_names: tuple[str, ...]) -> None:
    overlap = set(feature_names).intersection(FORBIDDEN_FEATURE_NAMES)
    if overlap:
        raise ValueError(f"Forbidden leakage features detected: {sorted(overlap)}")
    if len(feature_names) != len(set(feature_names)):
        raise ValueError("Duplicate feature names in schema")


def calibrate_threshold_on_validation(
    scores: np.ndarray,
    y_true: np.ndarray,
    *,
    max_fpr: float = 0.03,
    n_candidates: int = 200,
) -> CalibrationResult:
    """Select anomaly decision threshold strictly on validation active-tower scores.

    Objective: maximize F1-score subject to `FPR <= max_fpr` (3% default balances
    high recall with manageable NOC false-alarm volume). If no candidate satisfies
    the constraint, selects the candidate with highest F1 and lowest FPR tiebreak.
    """
    if scores.size == 0 or y_true.size != scores.size:
        raise ValueError("scores and y_true must be non-empty arrays of equal length")

    low = float(np.quantile(scores, 0.50))
    high = float(np.quantile(scores, 0.998))
    if high <= low:
        high = low + 1e-6
    candidates = np.unique(np.linspace(low, high, n_candidates))

    best_constrained: tuple[float, float, float, float, float] | None = None
    best_fallback: tuple[float, float, float, float, float] | None = None

    neg_mask = y_true == 0
    pos_mask = y_true == 1
    n_neg = max(1, int(np.sum(neg_mask)))
    n_pos = max(1, int(np.sum(pos_mask)))

    for thr in candidates:
        preds = scores >= thr
        tp = int(np.sum(preds & pos_mask))
        fp = int(np.sum(preds & neg_mask))
        fpr = fp / n_neg
        prec = tp / max(1, tp + fp)
        rec = tp / n_pos
        f1 = float(f1_score(y_true, preds.astype(np.int64), zero_division=0))

        # Maximize F1, then minimize FPR, then prefer slightly higher threshold.
        key = (f1, -fpr, float(thr))
        if best_fallback is None or key > (best_fallback[0], best_fallback[1], best_fallback[2]):
            best_fallback = (f1, -fpr, float(thr), prec, rec)

        if fpr <= max_fpr:
            if best_constrained is None or key > (
                best_constrained[0],
                best_constrained[1],
                best_constrained[2],
            ):
                best_constrained = (f1, -fpr, float(thr), prec, rec)

    if best_constrained is not None:
        f1, neg_fpr, thr, prec, rec = best_constrained
        return CalibrationResult(
            threshold=round(thr, 6),
            validation_f1=round(f1, 6),
            validation_precision=round(prec, 6),
            validation_recall=round(rec, 6),
            validation_fpr=round(-neg_fpr, 6),
            max_fpr_constraint=max_fpr,
            constraint_satisfied=True,
            candidates_evaluated=int(len(candidates)),
        )

    assert best_fallback is not None
    f1, neg_fpr, thr, prec, rec = best_fallback
    return CalibrationResult(
        threshold=round(thr, 6),
        validation_f1=round(f1, 6),
        validation_precision=round(prec, 6),
        validation_recall=round(rec, 6),
        validation_fpr=round(-neg_fpr, 6),
        max_fpr_constraint=max_fpr,
        constraint_satisfied=False,
        candidates_evaluated=int(len(candidates)),
    )


class HybridAnomalyDetector:
    """StandardScaler + IsolationForest paired with deterministic heartbeat detection."""

    def __init__(
        self,
        *,
        feature_names: tuple[str, ...] = FEATURE_NAMES,
        normalize_throughput: bool = True,
        n_estimators: int = 200,
        max_samples: int | str = "auto",
        contamination: float | str = 0.01,
        random_state: int = 42,
    ) -> None:
        _validate_feature_schema(feature_names)
        self.feature_names = feature_names
        self.normalize_throughput = normalize_throughput
        self.model_params: dict[str, Any] = {
            "n_estimators": n_estimators,
            "max_samples": max_samples,
            "contamination": contamination,
            "random_state": random_state,
        }
        self.pipeline = Pipeline(
            steps=[
                ("scaler", StandardScaler()),
                (
                    "isolation_forest",
                    IsolationForest(
                        n_estimators=n_estimators,
                        max_samples=max_samples,
                        contamination=contamination,
                        random_state=random_state,
                        n_jobs=1,  # deterministic reproducible scoring
                    ),
                ),
            ]
        )
        self.threshold: float = 0.0
        self.is_fitted: bool = False
        self.metadata: dict[str, Any] = {}

    def fit(self, X_normal: np.ndarray) -> "HybridAnomalyDetector":
        """Fit StandardScaler and IsolationForest strictly on normal training data."""
        if X_normal.ndim != 2 or X_normal.shape[1] != len(self.feature_names):
            raise ValueError(
                f"Expected shape (n_samples, {len(self.feature_names)}), got {X_normal.shape}"
            )
        if not np.all(np.isfinite(X_normal)):
            raise ValueError("Training matrix contains NaN or infinite values")

        self.pipeline.fit(X_normal)
        self.is_fitted = True
        return self

    def score_active_matrix(self, X_active: np.ndarray) -> np.ndarray:
        """Compute continuous anomaly scores (higher score = more anomalous)."""
        if not self.is_fitted:
            raise RuntimeError("HybridAnomalyDetector must be fitted before scoring")
        if X_active.size == 0:
            return np.empty((0,), dtype=np.float64)
        if X_active.shape[1] != len(self.feature_names):
            raise ValueError(
                f"Feature count mismatch: expected {len(self.feature_names)}, got {X_active.shape[1]}"
            )
        # Negate sklearn decision_function so higher values indicate greater anomaly.
        return (-self.pipeline.decision_function(X_active)).astype(np.float64)

    def predict_active_matrix(self, X_active: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Return `(predictions_bool, anomaly_scores)` for active feature rows."""
        scores = self.score_active_matrix(X_active)
        preds = scores >= self.threshold
        return preds, scores

    def calibrate_threshold(
        self,
        X_val_active: np.ndarray,
        y_val_active: np.ndarray,
        *,
        max_fpr: float = 0.03,
    ) -> CalibrationResult:
        """Calibrate decision threshold exclusively on validation active-tower rows."""
        val_scores = self.score_active_matrix(X_val_active)
        result = calibrate_threshold_on_validation(
            val_scores, y_val_active, max_fpr=max_fpr
        )
        self.threshold = result.threshold
        return result

    def detect_tower(
        self,
        telemetry: TowerTelemetry,
        telemetry_by_id: dict[str, TowerTelemetry],
        topology: NetworkTopology,
    ) -> DetectionResult:
        """Run unified hybrid detection on one tower observation."""
        if is_heartbeat_unavailable(telemetry):
            return DetectionResult(
                tower_id=telemetry.tower_id,
                is_anomaly=True,
                anomaly_score=None,
                threshold=None,
                method="heartbeat_outage",
                reason="Tower heartbeat unavailable; missing active KPI telemetry.",
            )

        vec = extract_active_feature_vector(
            telemetry,
            telemetry_by_id,
            topology,
            normalize_throughput=self.normalize_throughput,
        )
        if vec is None:
            return DetectionResult(
                tower_id=telemetry.tower_id,
                is_anomaly=True,
                anomaly_score=None,
                threshold=None,
                method="heartbeat_outage",
                reason="Active KPI vector incomplete or non-finite.",
            )

        score = float(self.score_active_matrix(vec.reshape(1, -1))[0])
        is_anom = bool(score >= self.threshold)
        return DetectionResult(
            tower_id=telemetry.tower_id,
            is_anomaly=is_anom,
            anomaly_score=round(score, 6),
            threshold=round(self.threshold, 6),
            method="isolation_forest",
            reason=(
                f"Anomaly score {score:.4f} >= threshold {self.threshold:.4f}."
                if is_anom
                else f"Anomaly score {score:.4f} < threshold {self.threshold:.4f}."
            ),
        )

    def detect_snapshot(
        self,
        telemetry: tuple[TowerTelemetry, ...],
        topology: NetworkTopology,
    ) -> dict[str, DetectionResult]:
        """Run unified hybrid detection across all towers in a simulation snapshot."""
        tmap = {t.tower_id: t for t in telemetry}
        return {
            t.tower_id: self.detect_tower(t, tmap, topology) for t in telemetry
        }

    def save(
        self,
        path: Path,
        *,
        extra_metadata: dict[str, Any] | None = None,
    ) -> None:
        """Serialize fitted pipeline, threshold, schema, and provenance via joblib."""
        if not self.is_fitted:
            raise RuntimeError("Cannot save an unfitted detector")
        path.parent.mkdir(parents=True, exist_ok=True)
        meta: dict[str, Any] = {
            "saved_at_utc": datetime.now(timezone.utc).isoformat(),
            "feature_names": list(self.feature_names),
            "normalize_throughput": self.normalize_throughput,
            "model_params": self.model_params,
            "threshold": float(self.threshold),
            "score_direction": "higher_is_more_anomalous (-decision_function)",
            "package_versions": {
                "python": platform.python_version(),
                "numpy": np.__version__,
                "scikit_learn": sklearn.__version__,
                "joblib": joblib.__version__,
            },
        }
        if extra_metadata:
            meta.update(extra_metadata)
        self.metadata = meta

        bundle = {
            "pipeline": self.pipeline,
            "feature_names": list(self.feature_names),
            "normalize_throughput": self.normalize_throughput,
            "model_params": self.model_params,
            "threshold": float(self.threshold),
            "metadata": meta,
        }
        joblib.dump(bundle, path)

    @classmethod
    def load(cls, path: Path) -> "HybridAnomalyDetector":
        """Load a trusted locally generated detector artifact and validate schema."""
        if not path.exists():
            raise FileNotFoundError(f"Model artifact not found: {path}")
        bundle = joblib.load(path)
        required_keys = {
            "pipeline",
            "feature_names",
            "normalize_throughput",
            "model_params",
            "threshold",
            "metadata",
        }
        missing = required_keys - set(bundle.keys())
        if missing:
            raise ValueError(f"Invalid model artifact; missing keys: {sorted(missing)}")

        feature_names = tuple(bundle["feature_names"])
        _validate_feature_schema(feature_names)

        detector = cls(
            feature_names=feature_names,
            normalize_throughput=bool(bundle["normalize_throughput"]),
            **bundle["model_params"],
        )
        detector.pipeline = bundle["pipeline"]
        detector.threshold = float(bundle["threshold"])
        detector.is_fitted = True
        detector.metadata = dict(bundle["metadata"])
        return detector
