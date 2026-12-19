# NetPulse AI — Limitations & Future Roadmap

## 1. Honest Current Limitations

| Area | Limitation | Impact |
|---|---|---|
| **Synthetic Data** | All coordinates, diurnal curves, RF propagation, queueing delays, and capacities are mathematical approximations. | Metrics (`F1`, latency, packet loss, health score) cannot be cited as real carrier accuracy or SLA performance. |
| **Root Cause Analysis** | Heuristic rule-based engine over observable KPIs. | Always returns `"probable_unconfirmed"`; cannot distinguish hardware faults, power cuts, or fiber cuts without alarms/field logs. |
| **Customer Impact** | `degraded_customers` and `service_degradation_pct` are synthetic weighted estimates (distinct from exact `served`/`unserved` simulator counts). | Useful for prioritizing incidents, not exact billing/SLA credit accounting. |
| **Single-Hop Recovery** | Optimization allows single-hop direct offload from source to operational adjacent receiver (`I ∩ J = ∅`). | Simpler and lower-latency for handover, but cannot model multi-hop transit rerouting across 2+ rings. |
| **Link/RF Faults** | Offloading users from a `backhaul_degradation` or `signal_interference` site does not fix the underlying link or RF impairment. | Network health stays largely unchanged unless traffic steering reduces load on impaired links. |
| **Single-Process Runtime** | FastAPI runs with `--workers 1` owning an in-memory `SimulationEngine` + SQLite WAL. | Cannot horizontally scale backend workers without external state coordination. |
| **Restart Semantics** | Restarting the backend starts a fresh simulation run with a full UUID4-suffixed `run_id` while retaining historical DB records. | Does not checkpoint/resume live mid-run RAM state. |
| **Security / Auth** | No authentication, RBAC, TLS termination, or multi-tenant isolation. | Intended strictly for local demonstration (`127.0.0.1` binding by default). |
| **Pre-existing Tool Warnings** | Local host Node `v22.17.1` logs `EBADENGINE` warnings from `eslint@10.17.0`'s cache chain (`>=22.18.0`); Starlette `1.11.2` logs `StarletteDeprecationWarning` for `httpx` vs `httpx2`. | Non-blocking locally; Docker frontend container uses `node:22-alpine` (`>=22.18`). |

## 2. Realistic Production Roadmap

1. **Multi-hop & Joint Radio/Backhaul Optimization:** Extend the MILP to model shared backhaul aggregation links and carrier-aggregation capacity constraints.
2. **Real-Time Streaming Architecture:** Decouple simulation/ingestion via Kafka/Redpanda, store time series in TimescaleDB/ClickHouse, and coordinate state across replicas with Redis/PostgreSQL.
3. **Richer ML Models & Drift Monitoring:** Add multivariate temporal models (sliding-window autoencoders / LSTM / graph neural nets), concept-drift alerts, and online threshold recalibration.
4. **Authentication & Audit Governance:** Add OIDC/JWT auth, RBAC (`viewer` / `operator` / `admin`), operator approval notes, and immutable audit exports.
5. **CI/CD Automation:** Add GitHub Actions running backend `pytest`, frontend `lint` / `build` / `vitest`, `npm audit`, and Docker Compose build smoke checks on every pull request.
6. **Geographic Map Layer & Accessibility Polish:** Optional Leaflet/MapLibre layer toggling between schematic topology and synthetic geo coordinates, plus automated Playwright accessibility sweeps.
