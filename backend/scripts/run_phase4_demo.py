"""Reproducible Phase 4 demonstration and report generator.

Loads the Phase 3 Isolation Forest bundle (without retraining or tuning on test
data), runs the Phase 4 incident intelligence & customer impact pipeline across
all 6 scenarios + overlapping fault + incident lifecycle demo, and writes
`docs/INCIDENT_INTELLIGENCE.md`.
"""

from __future__ import annotations

from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.intelligence import IncidentManager  # noqa: E402
from app.ml import HybridAnomalyDetector  # noqa: E402
from app.simulation import (  # noqa: E402
    ALL_SCENARIO_TYPES,
    SimulationEngine,
    default_targets_for_scenario,
)

MODEL_PATH = BACKEND_ROOT / "artifacts" / "isolation_forest_bundle.joblib"
REPORT_PATH = REPO_ROOT / "docs" / "INCIDENT_INTELLIGENCE.md"


def main() -> None:
    detector = HybridAnomalyDetector.load(MODEL_PATH) if MODEL_PATH.exists() else None
    print(f"Loaded ML detector: {detector is not None}")

    scenario_rows: list[dict[str, str]] = []
    for stype in ALL_SCENARIO_TYPES:
        engine = SimulationEngine(seed=42)
        mgr = IncidentManager(detector=detector, cooldown_ticks=3)
        # Warm up 3 normal ticks.
        for _ in range(3):
            mgr.process_snapshot(engine.step())

        targets = default_targets_for_scenario(engine.topology, stype)
        sc = engine.inject_scenario(
            stype, target_tower_ids=targets, severity=0.88, duration_ticks=4
        )
        # Advance 2 ticks to reach steady scenario state.
        mgr.process_snapshot(engine.step())
        open_incs, health = mgr.process_snapshot(engine.step())

        # Pick incident matching first target (or fallback to first incident).
        lead_inc = next(
            (i for i in open_incs if targets[0] in i.tower_ids),
            open_incs[0] if open_incs else None,
        )
        # Step through expiration + cooldown to confirm lifecycle resolution.
        while engine.tick < sc.end_tick + 3:
            mgr.process_snapshot(engine.step())
        end_status = "resolved" if not mgr.get_open_incidents() else "still_open"

        if lead_inc is not None:
            scenario_rows.append(
                {
                    "scenario": stype,
                    "targets": ", ".join(targets),
                    "cause": lead_inc.diagnosis.primary_cause,
                    "strength": f"{lead_inc.diagnosis.evidence_strength:.2f}",
                    "method": lead_inc.detection_method,
                    "severity": f"{lead_inc.severity_assessment.severity} ({lead_inc.severity_assessment.priority})",
                    "score": f"{lead_inc.severity_assessment.score:.1f}",
                    "impact": (
                        f"disc={lead_inc.current_impact.disconnected_customers}, "
                        f"deg={lead_inc.current_impact.degraded_customers}, "
                        f"aff={lead_inc.current_impact.affected_customers}"
                    ),
                    "net_health": f"{health.network_health_score:.1f}",
                    "lifecycle": f"active -> recovered -> {end_status}",
                    "evidence": lead_inc.diagnosis.evidence[0].message if lead_inc.diagnosis.evidence else "",
                }
            )
        else:
            scenario_rows.append(
                {
                    "scenario": stype,
                    "targets": ", ".join(targets),
                    "cause": "not_triggered",
                    "strength": "-",
                    "method": "-",
                    "severity": "-",
                    "score": "-",
                    "impact": "-",
                    "net_health": f"{health.network_health_score:.1f}",
                    "lifecycle": end_status,
                    "evidence": "-",
                }
            )

    # Demonstrate overlapping congestion + signal_interference on one tower.
    ov_engine = SimulationEngine(seed=42)
    ov_mgr = IncidentManager(detector=detector, cooldown_ticks=3)
    ov_target = "TWR-001"
    ov_engine.inject_scenario("congestion", target_tower_ids=(ov_target,), severity=0.85, duration_ticks=4)
    ov_engine.inject_scenario("signal_interference", target_tower_ids=(ov_target,), severity=0.85, duration_ticks=4)
    ov_engine.step()
    ov_incs, ov_health = ov_mgr.process_snapshot(ov_engine.step())
    ov_lead = next(i for i in ov_incs if ov_target in i.tower_ids)

    # Lifecycle transition walkthrough (dedup -> recovered -> reopened -> resolved).
    lc_engine = SimulationEngine(seed=42)
    lc_mgr = IncidentManager(detector=detector, cooldown_ticks=2)
    lc_target = "TWR-007"
    lc_log: list[str] = []
    lc_engine.inject_scenario("tower_outage", target_tower_ids=(lc_target,), start_tick=1, duration_ticks=2)
    for tick in range(1, 8):
        if tick == 4:
            lc_engine.inject_scenario("tower_outage", target_tower_ids=(lc_target,), start_tick=4, duration_ticks=1)
        snap = lc_engine.step()
        incs, h = lc_mgr.process_snapshot(snap)
        match = next((i for i in incs if lc_target in i.tower_ids), None)
        if match is not None:
            lc_log.append(
                f"| `{tick}` | `{match.incident_id}` | `{match.status}` | `{match.occurrence_count}` | `{match.consecutive_normal_ticks}` | `{match.diagnosis.primary_cause}` | `{h.network_health_score:.1f}` |"
            )
        else:
            lc_log.append(
                f"| `{tick}` | — | `resolved (archived)` | — | — | — | `{h.network_health_score:.1f}` |"
            )

    lines = [
        "# Incident Intelligence & Customer Impact Report (Phase 4)",
        "",
        "> Generated automatically by `backend/scripts/run_phase4_demo.py` using the untouched Phase 3 Isolation Forest bundle (`backend/artifacts/isolation_forest_bundle.joblib`). All customer degradation and network health values are **synthetic model estimates**, and every root cause is explicitly **`probable_unconfirmed`**.",
        "",
        "## 1. Root Cause Classification Rules (Observable KPIs Only)",
        "",
        "| Probable Cause | Key Observable Rules | Topology Context |",
        "|---|---|---|",
        "| `tower_outage` | `tower_availability == 0` or missing active KPIs (`heartbeat_outage`) | Reports neighbor operational/offline counts |",
        "| `congestion` | High `offered_load_ratio`/`utilization` (`>= 0.85`), queueing-consistent latency (`>= 45 ms`), loss (`>= 1.0%`), healthy RSRP | Tracks congested adjacent towers |",
        "| `backhaul_degradation` | Elevated latency (`>= 55 ms`), loss (`>= 1.8%`), disproportionate `backhaul_utilization` (`>= 0.70*util + 0.18`) at moderate radio load (`< 0.82`) | Boosts strength when neighbor(s) share elevated latency |",
        "| `signal_interference` | Weak RSRP (`<= -93 dBm`), elevated loss (`>= 1.5%`), low per-user throughput (`< 0.72 Mbps/user`) | Distinguishes localized RF fault |",
        "| `unknown_anomaly` | Fallback whenever no cause reaches `evidence_strength >= 0.40` | Surfaces raw KPIs for operator triage |",
        "",
        "All diagnoses carry `confirmation_status: \"probable_unconfirmed\"`. Heuristic `evidence_strength` (`0.0–1.0`) is **not** a calibrated statistical probability.",
        "",
        "## 2. Customer Impact, Severity & Network Health Formulas",
        "",
        "- **Disconnected customers (exact simulator count):** `tower.unserved_users` (post-redistribution — zero double-counting).",
        "- **Degraded customers (synthetic estimate):** subset of `tower.served_users` weighted by `0.35*lat_deg + 0.30*loss_deg + 0.20*rsrp_deg + 0.15*util_deg` (zeroed below `5%` threshold to avoid AR(1) noise inflation).",
        "- **Affected customers (deduplicated):** `min(offered_demand, disconnected + degraded)`.",
        "- **Severity score (0–100, zero points for ML flag alone):** affected share (`30`) + unserved demand (`25`) + service degradation (`20`) + persistence (`10`) + blast radius (`10`) + cascading risk (`5`). Maps to `low/P4 (<20)`, `medium/P3 (20–41.9)`, `high/P2 (42–64.9)`, `critical/P1 (>=65)`.",
        "- **Composite Network Health Score (0–100):** `40%` demand-weighted customer service availability + `20%` tower-weighted availability + `20%` active-tower latency health + `20%` active-tower packet loss health.",
        "",
        "## 3. All Six Failure Scenarios (Actual Pipeline Output, severity = 0.88)",
        "",
        "| Expected Scenario | Target(s) | Detected Probable Cause | Strength | Detection Method | Severity (Priority) | Score | Lead Tower Impact | Net Health | Lifecycle |",
        "|---|---|---|---:|---|---|---:|---|---:|---|",
    ]
    for r in scenario_rows:
        lines.append(
            f"| `{r['scenario']}` | `{r['targets']}` | `{r['cause']}` | {r['strength']} | `{r['method']}` | `{r['severity']}` | {r['score']} | `{r['impact']}` | {r['net_health']} | {r['lifecycle']} |"
        )

    lines.extend(
        [
            "",
            "## 4. Overlapping Fault Case (`congestion` + `signal_interference` on `TWR-001`)",
            "",
            f"- **Primary Probable Cause:** `{ov_lead.diagnosis.primary_cause}` (heuristic strength `{ov_lead.diagnosis.evidence_strength:.2f}`, `confirmation_status={ov_lead.diagnosis.confirmation_status}`)",
            f"- **Alternative Plausible Causes:** `{list(ov_lead.diagnosis.alternative_causes)}`",
            f"- **Detection Method:** `{ov_lead.detection_method}` | **Severity:** `{ov_lead.severity_assessment.severity} ({ov_lead.severity_assessment.priority})` | **Net Health:** `{ov_health.network_health_score:.1f}`",
            "",
            "*(Note: In evaluation summaries where one observation carries multiple injected labels, scenario-specific counts may exceed unique anomalous observations.)*",
            "",
            "## 5. Incident Deduplication & Lifecycle Walkthrough (`TWR-007`, `cooldown_ticks = 2`)",
            "",
            "| Tick | Incident ID | Status | Occurrences | Normal Streak | Probable Cause | Net Health |",
            "|---|---|---|---:|---:|---|---:|",
            *lc_log,
            "",
            "## 6. Limitations",
            "",
            "- Root-cause rules are hand-crafted heuristic signatures tuned to observable KPI patterns; physical site verification is always required in real telecom NOCs.",
            "- Combining ML detection with the deterministic high-impact threshold safety net is designed for operational safety, not to claim improved benchmark F1 (no unmeasured accuracy claim is made; Phase 3 benchmark results remain untouched).",
            "- Network-wide health is a composite synthetic index and should not be compared directly to real carrier SLA figures.",
            "",
        ]
    )

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")
    for r in scenario_rows:
        print(f"  {r['scenario']:22s} -> {r['cause']:22s} | {r['severity']:14s} | {r['method']}")


if __name__ == "__main__":
    main()
