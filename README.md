<!-- PROJECT HEADER -->
<div align="center">

<img src="frontend/public/favicon.svg" alt="NetPulse AI Logo" width="88" height="88" />

# NetPulse AI

### Intelligent Network Assurance & Self-Healing Telecom Digital Twin

**Detect anomalies. Diagnose incidents. Optimize recovery. Restore connectivity.**

A real-time telecom network simulation platform combining machine learning,
explainable incident intelligence, and mathematical optimization to demonstrate
intelligent network assurance and resilient service restoration.

<br/>

![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-6-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

![Scikit-learn](https://img.shields.io/badge/Scikit--learn-F7931E?style=flat-square&logo=scikitlearn&logoColor=white)
![SciPy](https://img.shields.io/badge/SciPy-HiGHS_MILP-8CAAE6?style=flat-square&logo=scipy&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?style=flat-square&logo=sqlite&logoColor=white)
![WebSocket](https://img.shields.io/badge/WebSocket-Real--Time-0891B2?style=flat-square)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-v4-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white)

![Tests](https://img.shields.io/badge/Tests-63_Passed-10B981?style=flat-square)
![Network](https://img.shields.io/badge/Network-30_Towers-2563EB?style=flat-square)
![Benchmarks](https://img.shields.io/badge/Benchmarks-36_Recovery_Cases-7C3AED?style=flat-square)
![Data](https://img.shields.io/badge/Data-Synthetic_Digital_Twin-F59E0B?style=flat-square)

<br/>

[Overview](#overview) •
[Features](#core-capabilities) •
[Architecture](#system-architecture) •
[Benchmarks](#measured-results) •
[Installation](#getting-started) •
[Documentation](#documentation)

<br/>

<img src="docs/screenshots/overview.png" alt="NetPulse AI Network Operations Center Dashboard" width="100%" />

<sub>Enterprise Network Operations Center — live telemetry, network topology and customer availability monitoring.</sub>

</div>

---

## Overview

Telecommunication networks must maintain reliable connectivity despite
hardware outages, traffic surges, network congestion, backhaul degradation,
and signal interference.

Traditional reactive monitoring can identify failures, but identifying
an incident alone does not restore customer connectivity.

**NetPulse AI** addresses this problem through a closed-loop network
assurance platform that simulates a telecom network, detects abnormal
behavior, estimates customer impact, and generates optimized recovery
plans before applying them to the digital twin.

The system brings together three core engineering domains:

- **Artificial Intelligence:** Machine learning-based anomaly detection.
- **Network Engineering:** Telecom topology, telemetry, incident management,
  and customer availability.
- **Operations Research:** Capacity-constrained integer optimization for
  intelligent traffic redistribution.

> NetPulse AI is an independent research and engineering portfolio project.
> All network infrastructure, telemetry, and customer impact data are synthetic.
> It is not affiliated with any telecom operator and does not interact with
> real carrier infrastructure.

---

## Project Highlights

<div align="center">

| Digital Twin | Machine Learning | Recovery Optimization | Verification |
| :---: | :---: | :---: | :---: |
| **30 Towers** | **91.00% F1** | **36 Benchmarks** | **63 Tests** |
| Across 5 metro zones | Hybrid anomaly detector | 12 scenarios × 3 seeds | 48 backend + 15 frontend |
| **6 Failure Types** | **0.9983 ROC-AUC** | **0 Capacity Violations** | **6 Tested Viewports** |
| Reproducible scenarios | Active-tower Isolation Forest | Across recovery benchmarks | Desktop to mobile |

</div>

All measurements are obtained from the synthetic digital twin or its
controlled evaluation datasets.

---

## Core Capabilities

| Capability | Description |
| :--- | :--- |
| **Telecom Digital Twin** | 30 interconnected cell towers across 5 synthetic metro zones, with deterministic topology, correlated telemetry and dynamic customer demand. |
| **Live Network Monitoring** | Real-time WebSocket streaming, interactive network topology, KPI sparklines and telemetry charts. |
| **Fault Simulation** | Six reproducible failure scenarios with configurable severity, target towers and duration. |
| **ML Anomaly Detection** | Isolation Forest combined with deterministic heartbeat checks, evaluated against a threshold baseline. |
| **Incident Intelligence** | Explainable probable root causes, customer impact estimation, severity scoring and incident lifecycle tracking. |
| **Self-Healing Optimization** | Two-stage integer MILP optimization that prioritizes customer restoration and minimizes modeled allocation cost. |
| **Safe Recovery Execution** | Non-mutating preview, version validation, duplicate-application prevention and atomic recovery execution. |
| **Persistent Audit Trail** | SQLite WAL persistence for telemetry, incidents, simulation runs and applied recovery plans. |
| **Enterprise NOC Interface** | Four responsive, lazy-loaded dashboards with interactive topology, accessible controls and reduced-motion support. |

---

## Network Digital Twin

The platform simulates 30 telecom towers distributed across five
synthetic metropolitan zones.

| Metro Zone | Towers |
| :--- | ---: |
| Core CBD | 6 |
| Technology Corridor | 6 |
| Dense Residential | 7 |
| Transit Ring | 6 |
| Suburban Edge | 5 |
| **Total** | **30** |

The simulated topology includes:

- 56 symmetric neighboring connections.
- Haversine distance calculations.
- Deterministic seeded random generation.
- Diurnal customer demand patterns.
- AR(1) temporally correlated telemetry.
- Dynamic utilization and capacity constraints.
- Explicit handling of unavailable metrics during tower outages.

### Supported Network Failure Scenarios

| Scenario | Simulated Behavior |
| :--- | :--- |
| Network Congestion | Increased load and service degradation. |
| Tower Outage | Loss of tower availability and heartbeat. |
| Sudden Traffic Spike | Rapid increase in customer demand. |
| Backhaul Degradation | Reduced transport-link performance. |
| Signal Interference | Degraded radio signal and service quality. |
| Multi-Tower Failure | Simultaneous outages across multiple towers. |

Each scenario supports configurable severity and duration.

<p align="center">
  <img src="docs/screenshots/multi-tower-failure.png" alt="Multi-tower failure simulation" width="100%" />
</p>

---

## System Architecture

NetPulse AI follows a modular architecture with independent simulation,
machine learning, incident intelligence, optimization, persistence,
and presentation layers.

```mermaid
flowchart TD
    subgraph ENGINE["Network Intelligence Engine"]
        SIM["Digital Twin Engine<br/>30 Towers · 6 Failure Scenarios"]
        TEL["Synthetic Network Telemetry"]
        ML["Hybrid Anomaly Detection<br/>Isolation Forest + Heartbeat"]
        RCA["Incident Intelligence<br/>Probable Root Cause + Customer Impact"]
        OPT["Recovery Optimizer<br/>HiGHS MILP vs Greedy"]

        SIM --> TEL
        TEL --> ML
        ML --> RCA
        RCA --> OPT
        SIM --> OPT
        OPT -->|"Validated operator-approved recovery"| SIM
    end

    subgraph SERVICES["Backend Services — FastAPI"]
        API["REST API"]
        WS["WebSocket Hub"]
        DB[("SQLite + WAL")]
    end

    subgraph CLIENT["Enterprise NOC — React + TypeScript"]
        UI["Overview"]
        INC["Incidents"]
        HEAL["Self-Healing"]
        BENCH["ML & Benchmarks"]
        STATE["Zustand + TanStack Query"]
    end

    TEL --> WS
    SIM --> DB
    API <--> SIM
    API <--> OPT
    API <--> DB

    WS --> STATE
    API <--> STATE

    STATE --> UI
    STATE --> INC
    STATE --> HEAL
    STATE --> BENCH

    classDef engine fill:#0F766E,color:#fff,stroke:#2DD4BF
    classDef service fill:#1E3A5F,color:#fff,stroke:#60A5FA
    classDef client fill:#581C87,color:#fff,stroke:#C084FC

    class SIM,TEL,ML,RCA,OPT engine
    class API,WS,DB service
    class UI,INC,HEAL,BENCH,STATE client
```

For the detailed architecture, see
[System Architecture](docs/ARCHITECTURE.md).

---

## Self-Healing Recovery Engine

Unlike monitoring-only systems, NetPulse AI goes beyond anomaly detection
by generating feasible traffic redistribution plans.

The recovery optimizer uses a two-stage lexicographic
**Mixed-Integer Linear Programming (MILP)** formulation implemented with
SciPy and the HiGHS solver.

### Optimization Objectives

1. Maximize the number of customers whose service can be restored.
2. Minimize modeled congestion, distance, and receiver health penalties
   while preserving the optimal restoration count.

### Recovery Constraints

- Only operational neighboring towers may receive redistributed traffic.
- Receiving towers must respect the configured 85% safe-capacity ceiling.
- Customer demand must be conserved exactly.
- Recovery allocations must remain integer-valued.
- Insufficient capacity must be reported explicitly.
- Recovery previews must not mutate the live simulation.

### Operator-Controlled Recovery Workflow

```mermaid
flowchart LR
    A["Detect Failure"] --> B["Analyze Impact"]
    B --> C["Pause Simulation"]
    C --> D["Generate Preview"]
    D --> E["Compare MILP vs Greedy"]
    E --> F{"Plan Valid?"}
    F -->|"Yes"| G["Apply Recovery"]
    F -->|"Stale or Invalid"| D
    G --> H["Verify Restored Service"]
    H --> I["Persist Audit Record"]
    I --> J["Resume Simulation"]
```

The system rejects stale recovery plans using state-version checks and
prevents duplicate application through idempotency safeguards.

<p align="center">
  <img src="docs/screenshots/recovery-comparison.png" alt="MILP versus greedy recovery preview" width="100%" />
</p>

---

## Measured Results

> All results in this section are based on synthetic data and controlled
> simulation experiments. They are not measurements from a real telecom network.

### 1. Machine Learning Evaluation

The anomaly detection pipeline uses `StandardScaler` and
`IsolationForest`, with deterministic heartbeat detection for offline towers.

Training, calibration and testing use separate episode seeds to prevent
data leakage.

| Dataset | Seeds |
| :--- | :--- |
| Normal training episodes | 101–106 |
| Validation and threshold calibration | 201–203 |
| Held-out test episodes | 301–305 |

**Held-out evaluation size: 27,000 telemetry observations.**

| Model | Precision | Recall | F1-Score | FPR | ROC-AUC | PR-AUC |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Hybrid Isolation Forest | **0.8542** | 0.9737 | **0.9100** | **0.0046** | — | — |
| Hybrid Threshold Baseline | 0.8463 | **0.9765** | 0.9068 | 0.0049 | — | — |
| Active-Only Isolation Forest | **0.7931** | 0.9603 | **0.8687** | **0.0046** | **0.9983** | 0.8778 |
| Active-Only Threshold Baseline | 0.7831 | **0.9645** | 0.8644 | 0.0049 | 0.9959 | **0.9764** |

#### Key Findings

- Hybrid anomaly detection achieved an F1-score of **91.00%**.
- Active-tower Isolation Forest achieved a ROC-AUC of **0.9983**.
- Normal-traffic false positive rate was **0.46%**.
- Isolation Forest achieved higher precision, F1-score and ROC-AUC
  than its corresponding threshold baseline.
- The threshold baseline achieved better recall, PR-AUC and
  inference speed.

The evaluation deliberately reports both hybrid and active-only results
to avoid overstating ML performance through deterministic outage detection.

ROC-AUC and PR-AUC are reported as scalar metrics because the stored
evaluation artifacts do not contain raw curve coordinates.

<p align="center">
  <img src="docs/screenshots/ml-benchmarks.png" alt="Machine learning evaluation dashboard" width="100%" />
</p>

[Read the complete ML evaluation report](docs/ML_EVALUATION.md)

---

### 2. Recovery Optimization Benchmarks

The HiGHS MILP optimizer was compared with a deterministic greedy
baseline using identical input snapshots and constraints.

| Benchmark Metric | Result |
| :--- | ---: |
| Recovery evaluations | **36** |
| Scenario configurations | 12 |
| Independent random seeds | 3 |
| Equal customer restoration count | 36/36 |
| Lower MILP modeled allocation cost | **30/36** |
| Exact ties | 6/36 |
| Greedy lower-cost outcomes | 0 |
| Recovery-induced capacity violations | **0** |

The optimizer also underwent 100 randomized multi-fault stress tests,
with no observed capacity or customer-conservation violations.

### 3. Shared-Capacity Contention Experiment

A controlled four-node experiment demonstrates a situation where
locally greedy allocation fails to achieve globally optimal recovery.

<div align="center">

| Recovery Strategy | Customers Restored | Customers Unserved |
| :--- | ---: | ---: |
| Greedy Baseline | 120 / 200 | 80 |
| **HiGHS MILP** | **200 / 200** | **0** |
| Exhaustive Mathematical Optimum | 200 / 200 | 0 |

**66.67% more customers restored than greedy in this controlled experiment.**

</div>

<p align="center">
  <img src="docs/screenshots/ml-contention.png" alt="Four-node shared-capacity experiment comparing greedy and MILP optimization" width="100%" />
</p>

Greedy allocation serves the largest failed source first, potentially
occupying capacity needed by a source with fewer eligible neighbors.
Joint integer optimization considers all competing demands together.

### 4. Live Multi-Tower Recovery Demonstration

In a separate 30-tower contention experiment, two towers experienced
simultaneous outages.

| Metric | Greedy | HiGHS MILP |
| :--- | ---: | ---: |
| Initial unserved customers | 1,852 | 1,852 |
| Restored customers | 1,441 | **1,496** |
| Remaining unserved customers | 411 | **356** |

The optimized recovery restored **55 additional simulated customers**
compared with greedy allocation in this specific experiment.

Full restoration is not guaranteed when neighboring towers lack
sufficient capacity.

> Modeled allocation cost represents congestion, distance and health
> penalties. It does not represent actual monetary savings.

[Read the complete recovery benchmark report](docs/RECOVERY_BENCHMARK.md)

---

## Enterprise NOC Dashboard

The frontend provides four dedicated operational workspaces.

| Workspace | Purpose |
| :--- | :--- |
| **Overview** | Real-time network health, customer availability, topology, fault injection and telemetry. |
| **Incidents** | Incident filtering, severity distribution, probable root causes, evidence and customer impact. |
| **Self-Healing** | Recovery readiness, optimized versus greedy comparison, validated execution and audit history. |
| **ML & Benchmarks** | Model evaluation, confusion matrices, scenario recall and optimization benchmarks. |

### Application Gallery

| Healthy Network | Tower Intelligence |
| :---: | :---: |
| <img src="docs/screenshots/overview.png" width="100%" alt="Network overview" /> | <img src="docs/screenshots/tower-detail.png" width="100%" alt="Tower detail" /> |

| Multi-Tower Failure | Incident Intelligence |
| :---: | :---: |
| <img src="docs/screenshots/multi-tower-failure.png" width="100%" alt="Multi-tower outage" /> | <img src="docs/screenshots/incidents.png" width="100%" alt="Incident management" /> |

| Recovery Preview | Applied Recovery |
| :---: | :---: |
| <img src="docs/screenshots/recovery-comparison.png" width="100%" alt="Recovery comparison" /> | <img src="docs/screenshots/recovery-applied.png" width="100%" alt="Applied recovery" /> |

| Machine Learning Evaluation | Mathematical Optimization |
| :---: | :---: |
| <img src="docs/screenshots/ml-benchmarks.png" width="100%" alt="ML benchmarks" /> | <img src="docs/screenshots/ml-contention.png" width="100%" alt="Contention benchmark" /> |

<details>
<summary><strong>View mobile responsive dashboard</strong></summary>

<br/>

<div align="center">
  <img src="docs/screenshots/mobile-overview.png" alt="Mobile responsive NOC dashboard" width="300" />
</div>

</details>

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Programming Languages** | Python, TypeScript |
| **Frontend** | React 19, Vite, Tailwind CSS v4 |
| **Data Visualization** | React Flow, Recharts, SVG |
| **State Management** | Zustand, TanStack Query |
| **Backend** | FastAPI, Uvicorn, Pydantic |
| **Machine Learning** | scikit-learn, NumPy, Pandas |
| **Optimization** | SciPy, HiGHS MILP |
| **Database** | SQLite WAL, SQLAlchemy |
| **Communication** | REST APIs, WebSockets |
| **Testing** | Pytest, Vitest, Testing Library |
| **Infrastructure** | Docker, Docker Compose, Nginx |
| **Version Control** | Git, GitHub |

---

## Repository Structure

```text
NetPulse-AI/
│
├── backend/
│   ├── app/
│   │   ├── api/                # REST and WebSocket endpoints
│   │   ├── db/                 # SQLite persistence models
│   │   ├── intelligence/       # Root cause and customer impact
│   │   ├── ml/                 # Anomaly detection pipeline
│   │   ├── optimization/       # MILP and greedy algorithms
│   │   ├── schemas/            # API contracts
│   │   ├── services/           # Runtime and service coordination
│   │   └── simulation/         # Telecom digital twin engine
│   ├── artifacts/              # Evaluation and benchmark reports
│   ├── scripts/                # Reproducible experiment scripts
│   ├── tests/                  # Backend automated tests
│   ├── requirements.txt
│   └── Dockerfile
│
├── frontend/
│   ├── src/
│   │   ├── api/                # API integration
│   │   ├── components/         # Reusable dashboard components
│   │   ├── hooks/              # Live telemetry hooks
│   │   ├── pages/              # Four operational dashboards
│   │   ├── store/              # Application state
│   │   ├── types/              # TypeScript contracts
│   │   └── utils/              # Formatting and utilities
│   ├── public/
│   ├── package.json
│   ├── nginx.conf
│   └── Dockerfile
│
├── docs/
│   ├── screenshots/
│   ├── ARCHITECTURE.md
│   ├── API_REFERENCE.md
│   ├── ML_EVALUATION.md
│   ├── RECOVERY_BENCHMARK.md
│   └── PHASE9_FINAL_VALIDATION.md
│
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

---

## Getting Started

### Prerequisites

- Git
- Docker Desktop or Docker Engine
- Docker Compose

Docker is the recommended installation method because it generates the
required ML artifacts and configures the application dependencies
automatically.

### 1. Clone the Repository

```bash
git clone https://github.com/Anav-000/NetPulse-AI.git
cd NetPulse-AI
```

### 2. Build and Start the Application

```bash
docker compose up --build -d
```

### 3. Open the Application

| Service | URL |
| :--- | :--- |
| NOC Dashboard | http://localhost:8080 |
| Backend Health API | http://localhost:8000/api/health |
| Swagger API Documentation | http://localhost:8000/docs |

If port `8080` is already occupied, use an alternative frontend port.

**Windows PowerShell:**

```powershell
$env:FRONTEND_PORT="8088"
docker compose up --build -d
```

**Linux / macOS:**

```bash
FRONTEND_PORT=8088 docker compose up --build -d
```

The dashboard will then be available at:

**http://localhost:8088**

### 4. Check Container Health

```bash
docker compose ps
docker compose logs --tail=50 backend
```

### 5. Stop the Application

```bash
docker compose down
```

The named SQLite volume preserves historical recovery and incident
records across ordinary container restarts.

---

## Local Development

<details>
<summary><strong>Windows PowerShell setup without Docker</strong></summary>

### Backend

From the project root:

```powershell
python -m venv backend\.venv

backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

backend\.venv\Scripts\python.exe backend\scripts\run_phase3_ml.py

backend\.venv\Scripts\python.exe backend\scripts\run_phase5_benchmark.py

Set-Location backend

.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Frontend

In another terminal, navigate to the project's `frontend` directory:

```powershell
npm ci
npm run dev
```

Open:

```text
http://localhost:5173
```

The Vite development server proxies `/api` and `/ws` requests to the
FastAPI backend.

</details>

---

## Demonstration Workflow

The following sequence demonstrates the complete network assurance
workflow.

1. Launch the dashboard and observe the healthy 30-tower network.
2. Select **Multi-Tower Failure** in scenario controls.
3. Target `TWR-001` and `TWR-002`.
4. Configure severity and duration, then inject the fault.
5. Observe tower availability, affected customers and unserved demand.
6. Open **Incidents** and inspect probable root causes and evidence.
7. Navigate to **Self-Healing** and pause the simulation.
8. Generate a recovery preview.
9. Compare HiGHS MILP with the greedy baseline.
10. Apply the optimized recovery plan.
11. Verify live customer availability and redistributed traffic.
12. Resume the simulation and inspect benchmark results.

For an interview-ready demonstration, see the
[Interview Demo Guide](docs/INTERVIEW_DEMO_GUIDE.md).

---

## Testing and Engineering Quality

<div align="center">

| Verification Component | Result |
| :--- | :---: |
| Backend automated tests | **48 Passed** |
| Frontend automated tests | **15 Passed** |
| Total automated tests | **63 Passed** |
| Frontend lint | **Passed** |
| TypeScript production build | **Passed** |
| Docker build and runtime | **Passed** |
| Responsive viewport validation | **6 Viewports** |
| Topology node overlap check | **0 Overlaps** |

</div>

### Run Backend Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

### Run Frontend Tests

From the project root:

```bash
cd frontend
npm run lint
npm run build
npx vitest run --pool=threads
```

### Implemented Engineering Safeguards

- Deterministic simulation and reproducible experiments.
- Separate ML training, validation and test episodes.
- Exact customer-demand conservation.
- Receiver capacity validation.
- Non-mutating recovery previews.
- Version-based stale-plan rejection.
- Idempotent recovery application.
- Database rollback on persistence failure.
- WebSocket reconnection with backoff.
- Bounded live telemetry history.
- React lazy loading and route-level code splitting.
- Regression tests for recovery topology visibility.

The initial production JavaScript entry bundle measured approximately
**297.78 kB**, with the redesigned pages loaded separately.

One earlier optimization test run encountered transient one-second
solver timeouts under concurrent CPU load. The optimization suite
subsequently passed, followed by a clean full backend run of 48 tests.

[Read the final validation report](docs/PHASE9_FINAL_VALIDATION.md)

---

## Documentation

| Document | Description |
| :--- | :--- |
| [Project Specification](docs/PROJECT_SPEC.md) | Scope, requirements and simulation design |
| [System Architecture](docs/ARCHITECTURE.md) | Component design and optimization formulation |
| [API Reference](docs/API_REFERENCE.md) | REST endpoints and WebSocket contracts |
| [ML Evaluation](docs/ML_EVALUATION.md) | Model training, evaluation and performance |
| [Incident Intelligence](docs/INCIDENT_INTELLIGENCE.md) | Root-cause rules and customer impact |
| [Recovery Benchmarks](docs/RECOVERY_BENCHMARK.md) | Optimization experiments and comparisons |
| [Implementation Plan](docs/IMPLEMENTATION_PLAN.md) | Development phases and acceptance criteria |
| [UI Redesign Plan](docs/UI_REDESIGN_PLAN.md) | Enterprise dashboard design system |
| [Core Validation](docs/FINAL_VALIDATION.md) | Original system validation |
| [Final UI Validation](docs/PHASE9_FINAL_VALIDATION.md) | Redesigned system verification |
| [Interview Demo Guide](docs/INTERVIEW_DEMO_GUIDE.md) | Demonstration workflow and technical Q&A |
| [Limitations & Roadmap](docs/LIMITATIONS_AND_ROADMAP.md) | Constraints and future development |

---

## Limitations

NetPulse AI is a functional engineering prototype, not a
production-certified telecom management system.

- All simulated network metrics and customer counts are synthetic.
- Root-cause classifications are heuristic and remain probable,
  rather than confirmed physical diagnoses.
- Recovery supports single-hop traffic redistribution only.
- Restoring customer service does not repair failed physical equipment.
- Full recovery depends on available neighboring capacity.
- The current runtime uses a single backend process.
- Multi-user authentication and authorization are outside the MVP scope.
- Solver runtimes may vary with workload and available CPU resources.

### Future Research Directions

- Real-world telecom telemetry integration.
- Predictive maintenance using temporal machine learning.
- Multi-hop network recovery optimization.
- Distributed event-stream processing.
- Multi-operator access control and audit management.
- CI/CD-based continuous regression testing.
- Cloud-native deployment and horizontal scalability.

---

## Author

<div align="center">

### Arnav Kumar

**Computer Science & Engineering**  
**National Institute of Technology Patna**

Interested in artificial intelligence, full-stack engineering,
distributed systems, network intelligence, and applied optimization.

[![GitHub](https://img.shields.io/badge/GitHub-Anav--000-181717?style=for-the-badge&logo=github)](https://github.com/Anav-000)

</div>

---

<div align="center">

**NetPulse AI**

*An engineering approach to intelligent, resilient and self-healing networks.*

If you find this project interesting, consider giving the repository a star.

[Back to Top](#netpulse-ai)

</div>
