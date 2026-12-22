# NetPulse AI — Enterprise NOC UI Redesign Plan (Phase 9A)

> **Status:** Proposal awaiting explicit approval before any implementation files are modified.
> **Branch:** `feature/enterprise-ui-redesign` (no commits or pushes without approval)
> **Scope:** Frontend-only visual, UX, topology, and responsive upgrade across all 4 existing routes. Zero backend API, WebSocket, ML model, solver, SQLite, or benchmark changes.

---

## 1. Current-State UI/UX Audit

Audited files across `frontend/src/` and `frontend/index.html` alongside live Phase 8 Docker QA findings (`docs/FINAL_VALIDATION.md`):

| Area | Current Implementation | Identified Issues & Opportunities |
|---|---|---|
| **Design tokens & typography** (`index.css`, `index.html`) | `#090d14` canvas, `#0f1623` surface, `#223047` border, `#dc2626` crimson accent. `index.html` loads no custom webfont (system fallback). No `prefers-reduced-motion` rules or custom scrollbar/focus polish. | Migrate to requested dark-navy palette (`#080D16` / `#101827` / `#253247` / `#E52632` + cyan live traffic `#06B6D4`/`#22D3EE`). Add explicit `prefers-reduced-motion` handling and crisp tabular numeric hierarchy while remaining offline-safe. |
| **Application shell** (`AppShell.tsx`) | Desktop sidebar (`w-56`/`w-16`) scrolls away on long pages (not sticky). `Tick` and UTC timestamp hidden below `lg:` (hidden at 150% DPI scaling on 1440 px laptops). | Make sidebar `sticky top-0 h-screen`. Keep compact `Tick` readout visible from `sm:`/`md:` upward. Refine brand mark (original geometric pulse/tower SVG — zero Airtel branding), status pills, and grouped simulation controls with clear running/paused state. |
| **Overview page** (`OverviewPage.tsx`, `ScenarioControlBar.tsx`) | KPI strip (2 rows at 1280/1440) **plus** full `ScenarioControlBar` sit **above** `NetworkTopologyGraph`, pushing the topology below the initial viewport fold. KPI cards have no sparklines. | Prioritize **network topology within the first viewport**. Use a tighter 6-card single-row KPI strip (at `xl:`+) with honest live sparklines from real telemetry history. Make `ScenarioControlBar` collapsible/compact or reposition cleanly beside/below the topology toolbar so 30 towers appear immediately above the fold. |
| **Network topology** (`NetworkTopologyGraph.tsx`) — **Highest Priority** | Tiny `108 px` rectangular boxes with a dot and truncated name. Straight flat base edges. `spreadOverlappingPositions` uses `NODE_MIN_DX = 124`, `NODE_MIN_DY = 54`. No tower icons, zone boundaries, coverage rings, geographic-style grid, tower search, zone/status filters, or fullscreen mode. | Rebuild into a recognizable telecom NOC topology with custom SVG cell-tower icons, status rings, utilization micro-bars, 5 distinct synthetic metro zone convex/bounding hulls with labels, optional illustrative RF coverage rings toggle, subtle dark geographic graticule background, search + zone/status filter toolbar, fullscreen toggle, zoom/fit controls, rich legend, and refined animated dashed paths distinguishing **active (applied)** vs **projected** transfers. |
| **Tower Detail & Live Charts** (`TowerDetailDrawer.tsx`, `LiveTelemetryCharts.tsx`) | Clean data, `null` outage telemetry already rendered as `N/A`. Plain cards; lacks visual utilization meter and clear section hierarchy; no mini sparkline from `recent_history`. | Upgrade visual hierarchy with safe-capacity (`85%`) utilization bar, clear exact-vs-synthetic badges, optional `recent_history` mini latency/utilization sparkline, improved Recharts styling (cyan live demand, emerald served, amber latency, red loss, crisp legends and custom dark tooltips). |
| **Incidents page** (`IncidentsPage.tsx`) | Functional table + drawer with `Probable — Unconfirmed` badge. `cause_history` rendered as flat arrow text; no visual milestone lifecycle timeline; weak visual distinction between `active`, `recovered` (service restored / cooldown), and `resolved` (physical fault cleared). | Improve severity bar indicators, search/filter ergonomics, table column hierarchy, and drawer layout with an **honest milestone lifecycle timeline** built strictly from existing fields (`first_seen_tick`, `last_seen_tick`, `recovered_at_tick`, `resolved_at_tick`, `occurrence_count`, `consecutive_normal_ticks`, `cause_history`). |
| **Self-Healing page** (`SelfHealingPage.tsx`) | Flat 4-button row. **Known Phase 8 UX bug:** right after applying (`v192 → v193`), amber `"Stale preview"` badge appears above the green `"Verified live apply"` banner. Single `BarChart` shows zero-height bars when MILP & Greedy tie at `0` unserved. | Upgrade to a clear **4-step visual stepper** (`Pause → Preview → Apply → Resume`). Suppress the `"Stale preview"` warning when `appliedReceipt.receipt.plan_id === activePlan.plan_id` (show `"Applied — live state updated"` instead). Keep stale-plan rejection and disabled Apply strictly intact. Add a companion **Modeled Allocation Cost & Peak Receiver Utilization** comparison chart alongside Unserved/Degraded, explicitly labeling cost as non-financial. |
| **ML & Benchmarks page** (`BenchmarksPage.tsx`) | Clean tables, basic 4-box confusion matrices, recall `BarChart`, and simple 3-box contention summary. **Verified fact:** `backend/artifacts/ml_evaluation.json` contains scalar `roc_auc`/`pr_auc` only — **NO ROC/PR curve coordinate arrays**. | Keep **truthful scalar ROC-AUC / PR-AUC metrics only** (zero fabricated curves) with an explicit explanatory note. Upgrade confusion matrices with row/class percentages and visual heat intensity, highlight baseline superiority (PR-AUC `0.9764` vs `0.8778`, `signal_interference` recall, inference speed), add a **clean inline SVG diagram** of the 4-node shared-capacity contention experiment (`S1`/`S2` → `R_BIG`/`R_ALT`), and polish the 12-scenario benchmark table with filter/seed selector. |

---

## 2. Target Design System

### Color Palette (`frontend/src/index.css` `@theme`)

| Token | Value | Role |
|---|---|---|
| `--color-canvas` | `#080D16` | Deep dark-navy app background |
| `--color-surface` | `#101827` | Primary cards, sidebar, header, drawers |
| `--color-surface-elevated` | `#162033` | Nested metrics, inputs, hover rows, tooltips |
| `--color-surface-overlay` | `#0B1220` | Topology viewport canvas backdrop |
| `--color-border-subtle` | `#253247` | Hairline structural borders |
| `--color-border-strong` | `#364761` | Focus/active borders, modal & drawer dividers |
| `--color-accent` | `#E52632` | Restrained telecom crimson (active nav, primary CTA, focus) |
| `--color-accent-hover` | `#C81E28` | Hover state for primary crimson actions |
| `--color-accent-soft` | `rgba(229, 38, 50, 0.14)` | Subtle active highlight wash |
| `--color-status-healthy` | `#10B981` | Operational towers, restored service, optimal status |
| `--color-status-warning` | `#F59E0B` | Degraded towers, cooldown, caveats, baseline wins |
| `--color-status-congested` | `#F97316` | Congested towers (distinct from degraded/offline) |
| `--color-status-critical` | `#EF4444` | Offline towers, critical P1 incidents, errors |
| `--color-live-traffic` | `#06B6D4` / `#22D3EE` | Active telemetry streams, applied offloads, offered demand |

### Typography, Spacing & Motion
- **Offline-safe font strategy:** Keep clean geometric system/sans & monospace stacks in `index.css` (`"Inter", "Segoe UI", system-ui, -apple-system, sans-serif` and `"JetBrains Mono", ui-monospace, SFMono-Regular, Consolas, monospace`) so Docker builds and offline evaluation never fail on external Google Fonts requests. Optionally refine letter-spacing, weight steps (`500`/`600`/`700`), and enforce `.tabular-nums` on every live numeric readout.
- **Shadows & depth:** Restrained elevation shadows (`0 1px 2px rgba(0,0,0,0.35)`, drawer shadow `-12px 0 32px rgba(0,0,0,0.45)`) instead of glowing borders or decorative gradients.
- **Motion & reduced-motion:** Subtle CSS transitions (`150 ms`) and dashed stroke-dashoffset flow animation for active offload/projected recovery links only. Wrap all animations in `@media (prefers-reduced-motion: reduce)` guards (disabling dash flow, spin/pulse indicators, and smooth view animations).
- **Branding compliance:** Original **NetPulse AI** geometric signal-pulse emblem. Zero Airtel logos, trademarks, or proprietary layouts.
- **Synthetic/heuristic honesty:** Persistent `Simulated Digital Twin` badge, `Probable — Unconfirmed` root-cause badges, `N/A` for null outage metrics, scalar-only ROC/PR-AUC note, and explicit non-financial label on modeled allocation cost.

---

## 3. Component & Page Redesign Proposals

### 3.1 Shell & Navigation (`AppShell.tsx`, `Primitives.tsx`)
- **Sticky sidebar:** `md:sticky md:top-0 md:h-screen` so navigation, Backend/ML status indicators, and the synthetic disclaimer remain pinned while scrolling long views.
- **Refined top header:** Single compact command strip showing:
  - Mobile menu button (`<md`)
  - `Simulated Digital Twin` badge
  - WebSocket live indicator (static solid dot under reduced motion, subtle indicator when live) + `Resync` button when disconnected
  - `Tick` readout visible from `sm:` upward (fixing 150% DPI laptop hiding), UTC timestamp from `lg:` upward
  - Grouped simulation controls (`Start/Pause/Resume`, `Step`, speed selector, `Reset` with accessible modal confirmation).
- **Enhanced `Primitives.tsx`:**
  - `KpiCard`: compact layout supporting an optional lightweight inline SVG sparkline (`Sparkline` component, zero extra chart overhead), subtle left/top semantic accent hairline, accessible tooltip/sublabel, and `tabular-nums`.
  - `Panel`: refined `#101827` surface, crisp `#253247` border, subtle shadow, optional compact padding variant for high-density layouts.
  - Accessible focus-visible ring (`outline-2 outline-offset-2 outline-accent`) across interactive elements.

### 3.2 Network Topology — Highest Priority (`NetworkTopologyGraph.tsx`)
Replaces the tiny 108 px boxes with a dedicated enterprise telecom topology visualization:
- **Custom SVG Telecom Tower Nodes (`TowerNode`):**
  - Recognizable minimalist lattice-mast tower silhouette SVG with dual signal arcs inside a circular status beacon, flanked by compact high-contrast readout (`TWR-001`, zone indicator dot, utilization % or `OFF`, micro utilization bar with `85%` safe-threshold tick).
  - Visual distinction by status: Healthy (emerald), Degraded (amber), Congested (orange), Offline (red with slashed/dimmed mast & subtle critical ring).
  - Subtle badge indicator when a tower is sending/receiving an offload (`+in` / `-out`) or flagged as an anomaly.
  - Fixed bounding footprint (`w-[126px]` / ~`68px` tall) with updated collision spacing (`NODE_MIN_DX = 148`, `NODE_MIN_DY = 84`, increased iteration budget) to guarantee **`overlapCount: 0`** in dense metro clusters without obscuring labels.
- **Synthetic Geographic Backdrop & 5 Metro Zone Boundaries:**
  - Subtle dark navy coordinate graticule grid (`#0B1220` backdrop + hairline `#182438` grid) with a subtle corner watermark: `Synthetic Metro Grid — Not Real Coordinates`.
  - Soft translucent **zone hulls** (padded rounded convex hulls / bounding ellipses computed deterministically in pure TypeScript from each zone's layout positions — **never recalculated on telemetry ticks!**) distinguishing Core CBD, Tech Corridor, Dense Residential, Transit Ring, and Suburban Edge with subtle tinted labels positioned cleanly outside node centers.
  - Optional toggleable **illustrative RF coverage rings** (soft concentric dashed circles behind each tower icon, clearly labeled *Illustrative Coverage*).
- **Interactive Controls Toolbar (above/over canvas):**
  - **Tower search** (filters/highlights matching ID or name; `Enter` selects and focuses tower)
  - **Zone filter** chips/dropdown (`All Zones` + 5 zones)
  - **Status filter** (`All`, `Healthy`, `Degraded`, `Congested`, `Offline`)
  - **Coverage rings toggle** & **Zone hulls toggle**
  - **Fullscreen mode toggle** (expands canvas to viewport overlay via CSS fixed inset + `Esc` to exit, safe across browsers including mobile)
  - **Zoom / Fit-view** controls (re-styled React Flow `<Controls />` matching `#101827`/`#253247`)
  - Filtered-out nodes dim gracefully (`opacity: 0.22`) while preserving graph topology context.
- **Transfer Edge Semantics (subtle, `prefers-reduced-motion` aware):**
  - **Base adjacency edges:** subtle `#2A3B54` straight/curved links (`strokeWidth: 1.25`, slightly brighter on hover/selected tower's neighbors).
  - **Applied active offloads (`activeAllocations`):** **Cyan** (`#22D3EE`) dashed directional edges with animated dash flow (disabled under `prefers-reduced-motion`) and compact `+users` pills.
  - **Projected recovery transfers (`previewTransfers`):** **Emerald** (`#10B981`) dotted/dashed thicker directional edges with animated dash flow and `Proj. +users` pills — visually unmistakable from applied cyan offloads.
- **Zero re-layout on WebSocket ticks:** Layout coordinates, zone hulls, and base adjacency edges remain memoized strictly on topology key (`tower_id:x:y`), never recomputed per incoming WS telemetry frame.
- **Legend bar:** Clearly groups Tower Status (with icons/text + color), Transfer Paths (`Active applied offload (cyan)` vs `Projected preview (emerald)`), and 5 Synthetic Metro Zones.
- **Full interaction preservation:** Clicking any tower opens `TowerDetailDrawer` identically to before.

### 3.3 Overview Page (`OverviewPage.tsx`, `ScenarioControlBar.tsx`, `TowerDetailDrawer.tsx`, `LiveTelemetryCharts.tsx`)
- **Viewport-first layout order:**
  1. Compact **6-card KPI strip** (`grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-2.5`): Network Health, Tower Availability, Customer Availability, Served Customers, Unserved Demand, Critical Incidents — each featuring a genuine live sparkline:
     - Customer Availability, Served, Unserved, Critical/Active Incidents derived directly from `historyPoints` (exact backend fields).
     - Tower Availability derived from `(summary.total_towers - p.outage_towers) / summary.total_towers * 100`.
     - Network Health buffered per tick in a bounded 60-point ring buffer inside `nocStore` (`healthHistory`), cleared on run change/reset (zero fabrication of pre-connection history!).
  2. **Live Network Topology panel immediately above the fold** (`h-[500px] xl:h-[540px]` at desktop, responsive `h-[380px]` on mobile/tablet) with embedded compact toolbar.
  3. **Scenario Simulation Controls** cleanly placed immediately below topology (or expandable inline drawer bar toggled from the topology header, default compact single-row on desktop when healthy, expanded automatically when active scenarios exist) — keeping all 6 scenarios, target CSV + datalist, severity slider, duration, inject, clear, and feedback banners intact.
  4. **Live Telemetry Charts** (2-up grid at `lg:`): Demand vs Served (cyan offered demand area, emerald served area) + Latency & Packet Loss trends (amber latency, red packet loss, clear dual-axis labels & crisp tooltips).
- **Upgraded `TowerDetailDrawer.tsx`:** Visual utilization progress bar with `85%` safe-capacity marker, distinct *Exact Accounting* vs *Synthetic RF Estimates* sections, inline `recent_history` mini latency/utilization sparkline (when `recent_history.length > 1`), cleaner neighbor status list with capacity headroom hints, and preserved `N/A` outage handling and `Probable — Unconfirmed` badge.

### 3.4 Incidents Page (`IncidentsPage.tsx`)
- Polished 5-card severity KPI strip with subtle distribution bar (showing proportional P1–P4 share of active incidents).
- Tightened filter bar (search, status, severity, probable cause, `Include prior runs` checkbox).
- Improved table hierarchy: subtle status dot + semantic pill clearly distinguishing **Active** (fault ongoing), **Recovered** (service restored / cooldown ticks counting down), and **Resolved** (incident closed); severity score micro-bar; crisp monospace IDs & tick windows.
- Upgraded **Incident Detail Drawer:**
  - Explicit `Probable — Unconfirmed` banner and rule-based heuristic strength bar (labeled *Rule Match Score — Not Calibrated Probability*).
  - Customer Impact breakdown cards (`Disconnected`, `Est. Degraded`, `Affected / Peak`).
  - **Honest Milestone Lifecycle Timeline:** Vertical milestone list derived strictly from real `IncidentRecord` fields:
    1. First Observed (`T{first_seen_tick}`)
    2. Cause Changes (if `cause_history.length > 1`, showing sequence)
    3. Latest Observation (`T{last_seen_tick}`, `{occurrence_count}` observations)
    4. Service Restored / Cooldown (`T{recovered_at_tick}` if non-null, or cooldown progress `{consecutive_normal_ticks}` normal ticks)
    5. Resolved (`T{resolved_at_tick}` if non-null)
    *No fabricated intermediate per-tick snapshots.*
  - Visual factor bars for Severity Scoring (`points / max_points`), structured KPI evidence table, neighbor context box, and recommended diagnostic checklist.

### 3.5 Self-Healing Page (`SelfHealingPage.tsx`)
- **Visual 4-Step Guided Stepper:** Connected numbered step cards (`1. Pause` → `2. Preview` → `3. Apply` → `4. Resume`) showing completed / active / pending / disabled states clearly.
- **Post-apply UX fix:** Track `isAppliedCurrent = Boolean(appliedReceipt && activePlan && appliedReceipt.receipt.plan_id === activePlan.plan_id)`. When `isAppliedCurrent` is true, **hide the amber `"Stale preview"` badge** and render a clean emerald **`Applied — live state updated (v{based_on} → v{applied})`** pill. For truly stale previews (unapplied plan where `run_id` or `state_version` drifted), keep the exact amber badge text **`Stale preview — regenerate before applying`** and keep Apply disabled.
- **Side-by-side Strategy Cards (MILP vs Greedy):** Clearer selection indicator, projected-vs-applied badge, compact metric grid with explicit `B → A` delta highlighting, and explicit residual unserved / infeasible source warning box.
- **Dual Comparison Charts (`lg:grid-cols-2`):**
  1. *Unserved & Est. Degraded Users* (`Before` red, `Optimized MILP` emerald, `Greedy` cyan).
  2. *Modeled Allocation Cost & Peak Receiver Utilization* (clearly highlighting cost differences even when unserved users tie at `0`!), with explicit caption: **`Modeled congestion/distance penalty — not financial savings.`**
- **Transfer Table & Topology Overlay:** Purpose badge (`Restoration` vs `Proactive`), projected receiver util bar with `85%` limit line, and upgraded `NetworkTopologyGraph` overlay showing applied (cyan) vs projected (emerald) paths side-by-side.
- **Audit History Table:** Clearer run/state badges, strategy pills, cost, and timestamp column.

### 3.6 ML & Benchmarks Page (`BenchmarksPage.tsx`)
- **ML Anomaly Detection Section:**
  - Refined 4-card KPI strip highlighting IF F1, ROC-AUC, honest Baseline PR-AUC lead, and FPR.
  - **Scalar-only ROC/PR-AUC transparency card:** Explicitly notes that `ml_evaluation.json` stores verified scalar `roc_auc` and `pr_auc` only (no raw curve coordinate arrays), so no ROC/PR curves are plotted or synthesized.
  - Prominent **Honest Baseline Comparison** callout detailing every metric where the static threshold baseline outperforms Isolation Forest (PR-AUC `0.9764` vs `0.8778`, `signal_interference` recall, inference speed).
  - Upgraded **Confusion Matrices:** Show counts **plus** class percentages (e.g., TPR / TNR / FPR / FNR) with restrained semantic heat shading and axis labels (`Actual Normal / Anomaly` vs `Predicted Normal / Anomaly`).
  - Polished **Per-Scenario Held-Out Recall** Recharts bar chart (emerald `IF Hybrid`, cyan `Baseline`, clean margins — zero label clipping).
  - Compact seed provenance & model parameter strip.
- **Recovery Benchmark Section:**
  - Refined 4-card summary strip (`36` evals, `0` violations, served ties vs lower-cost wins, runtime).
  - **Inline SVG 4-Node Shared-Capacity Contention Diagram:** Clean vector visualization of `S1 (80, outage)` → `R_BIG` and `S2 (120, outage)` → `R_BIG & R_ALT`, visually contrasting Greedy filling `R_BIG` first (`120/200` restored, `80` stranded) vs HiGHS MILP (`200/200` restored, `0` stranded) with verified numbers from `bench.toy_shared_capacity_example`.
  - **12-Scenario Benchmark Table:** Add lightweight seed selector (`Seed 42`, `Seed 101`, `Seed 202` — whichever seeds are in `bench.summary.seeds`, plus `All Seeds`) and color-coded delta chips showing ties, cost reductions, and infeasible cases honestly.

---

## 4. File Change Plan

No backend files will be edited. No new npm dependencies are required (reusing React 19, Tailwind CSS v4, `@xyflow/react` 13.1, Recharts 3.11, `lucide-react` 1.94, Zustand 5.1, TanStack Query 5.108).

| Phase | Action | File | Purpose |
|---|---|---|---|
| **9B** | Modify | `frontend/src/index.css` | New `#080D16` / `#101827` / `#253247` / `#E52632` / `#22D3EE` tokens, subtle elevation vars, `prefers-reduced-motion` rules, dashed edge flow keyframes, focus polish |
| **9B** | Modify | `frontend/index.html` | Update theme-color meta tag and page metadata cleanly (offline-safe, no external CDN dependency) |
| **9B** | Modify | `frontend/src/components/ui/Primitives.tsx` | Upgrade `KpiCard` (optional sparkline + accent line), `Panel`, `Badge`, `LoadingState`, `EmptyState`, `ErrorState` |
| **9B** | Create | `frontend/src/components/ui/Sparkline.tsx` | Tiny zero-dependency SVG sparkline component (respects `tabular-nums` / `aria-hidden` / null gaps) |
| **9B** | Modify | `frontend/src/components/layout/AppShell.tsx` | Sticky sidebar, original geometric NetPulse emblem, visible Tick at `sm:`/`md:`, refined simulation controls |
| **9B** | Modify | `frontend/src/store/nocStore.ts` | Add bounded `healthHistory` ring buffer (max 60 points, populated strictly from live `summary.network_health_score`, reset on run change) |
| **9C** | Modify | `frontend/src/utils/format.ts` | Add zone tint/fill helpers for hulls, refined status/transfer palette helpers |
| **9C** | Create | `frontend/src/components/topology/topologyLayout.ts` | Pure memoizable helpers for `spreadOverlappingPositions` (updated spacing), zone bounding/convex hulls, and coverage ring metadata |
| **9C** | Modify | `frontend/src/components/topology/NetworkTopologyGraph.tsx` | Full enterprise telecom topology: SVG tower icons, zone hulls, coverage rings toggle, search/zone/status filters, fullscreen mode, animated active vs projected edges, rich legend |
| **9C** | Modify | `frontend/src/pages/OverviewPage.tsx` | Viewport-first topology order, sparkline-enabled 6 KPI cards, compact/collapsible scenario bar layout |
| **9C** | Modify | `frontend/src/components/telemetry/ScenarioControlBar.tsx` | Refined compact enterprise styling, optional collapsible body while preserving all 6 scenario inputs and feedback |
| **9C** | Modify | `frontend/src/components/topology/TowerDetailDrawer.tsx` | Safe-capacity utilization bar, `recent_history` sparkline, clearer exact-vs-synthetic sections |
| **9C** | Modify | `frontend/src/components/charts/LiveTelemetryCharts.tsx` | Cyan/emerald/amber/red Recharts polish, crisp dual-axis legends and custom tooltips |
| **9D** | Modify | `frontend/src/pages/IncidentsPage.tsx` | Severity distribution bar, improved table hierarchy, honest milestone lifecycle timeline drawer |
| **9D** | Modify | `frontend/src/pages/SelfHealingPage.tsx` | 4-step visual stepper, post-apply badge fix, dual comparison charts (Unserved + Cost/Peak Util), transfer util bars |
| **9D** | Create | `frontend/src/components/benchmarks/ContentionDiagram.tsx` | Clean inline SVG diagram of the 4-node shared-capacity exhaustive-verified experiment |
| **9D** | Modify | `frontend/src/pages/BenchmarksPage.tsx` | Scalar-only ROC/PR-AUC honesty card, percentage-annotated confusion matrices, baseline superiority callout, contention diagram, seed selector on benchmark table |
| **9E** | Modify | `frontend/src/App.test.tsx`, `frontend/src/store/nocStore.test.ts` | Update/expand unit & integration tests (without weakening any existing assertion) covering sparklines, topology filtering helpers, post-apply badge suppression, and stepper |
| **9E** | Modify | `docs/screenshots/*.png`, `README.md` | Capture fresh Docker screenshots (`http://127.0.0.1:8088/`) and update README screenshots/captions if changed |

---

## 5. Functional Risks & Mitigations

1. **Zustand v5 unstable selector infinite loop:** Creating inline `[]` or `{}` fallbacks inside selectors triggers `useSyncExternalStore` loops. *Mitigation:* Always declare module-level empty constants (`EMPTY_TRANSFERS`, `EMPTY_SCENARIOS`, `EMPTY_POINTS`) and primitive selectors.
2. **React Flow dense-cluster node occlusion:** Enlarging tower nodes beyond `108 px` could cause overlap in Core CBD. *Mitigation:* Update `NODE_MIN_DX = 148`, `NODE_MIN_DY = 84` (matching rendered node box + margin), increase solver iterations to `60`, and verify **`overlapCount: 0`** programmatically in the browser.
3. **Per-tick React Flow re-layout flicker:** Recomputing positions or zone hulls on each WS frame causes jitter and wasted CPU. *Mitigation:* Key layout and hull memos strictly on `tower_id:x:y` strings; only `data.tower` and overlay edges update per tick.
4. **TypeScript 6 strictness (`erasableSyntaxOnly: true`, `verbatimModuleSyntax: true`):** No TS `enum`s, no parameter properties, explicit `import type { ... }`, zero unused locals. *Mitigation:* Use `as const` objects and string unions throughout; validate with `npm run build` (`tsc -b && vite build`).
5. **Preserving existing test contracts:** `App.test.tsx` asserts exact texts (`NetPulse AI`, `Simulated Digital Twin`, `No matching incidents`, `Self-Healing Recovery Workflow`, `No applied recovery events yet`, `ML evaluation artifact unavailable`, `Recovery benchmark unavailable`, `Stale preview — regenerate before applying`, and disabled `Apply Optimized` button when stale). *Mitigation:* Preserve all of those exact labels/states while improving presentation.
6. **Lazy-loaded chunk budget & Vitest Windows pool:** Keep all 4 routes lazy-loaded inside `App.tsx`, ensure initial JS bundle stays well below Vite's `500 kB` threshold, and run `npx vitest run --pool=threads`.
7. **Post-apply stale badge regression:** Suppressing the amber stale badge must apply **only** when `appliedReceipt?.receipt.plan_id === activePlan?.plan_id`, never when a different unapplied preview becomes stale. *Mitigation:* Add an explicit Vitest test verifying both states (stale unapplied → badge shown + Apply disabled; just-applied matching `plan_id` → emerald applied badge shown + Apply disabled).
8. **Synthetic / offline safety:** No external font CDNs, no invented ROC/PR curves, no Airtel branding, no client-side calculation pretending to replace backend recovery math.

---

## 6. Measurable Acceptance Criteria

### Phase 9B (Tokens, Layout & Navigation)
- `@theme` tokens match `#080D16`, `#101827`, `#253247`, `#E52632`, emerald, amber, red, cyan.
- `prefers-reduced-motion: reduce` disables dash-flow/spin/pulse transitions in CSS.
- Desktop sidebar stays pinned (`sticky top-0 h-screen`) while scrolling; `Tick` remains visible at `1280`, `1440`, `1920` (and compact `768`/`955` DPI-scaled widths).
- Zero new npm dependencies added; `npm run lint` and `npm run build` pass.

### Phase 9C (Network Topology & Overview)
- Topology renders **within the first viewport** on `1920×1080` and `1440×900`.
- All 30 towers render with recognizable SVG tower icons, readable IDs, status color + indicator, and utilization (or `OFF`).
- Zero overlapping tower bounding boxes (`overlapCount: 0` measured in browser DOM).
- 5 distinct synthetic metro zone hulls visible and labeled as synthetic; coverage rings toggleable; search, status filter, zone filter, fullscreen, zoom, and fit-view all functional.
- Active applied offloads (cyan) and projected preview transfers (emerald) are visually distinct and animated smoothly when motion is allowed.
- Zero topology re-layout on incoming WebSocket telemetry ticks.
- `TowerDetailDrawer` opens cleanly on click with `N/A` outage metrics and safe-capacity utilization bar.
- KPI sparklines reflect real backend/buffered values only.

### Phase 9D (Incidents, Self-Healing & ML/Benchmarks)
- Incidents table and drawer display active vs recovered vs resolved clearly plus an honest milestone timeline from real `IncidentRecord` fields.
- Self-Healing displays the 4-step stepper, fixes the post-apply stale badge contradiction, retains stale-preview rejection (`409` + disabled Apply), shows both Unserved/Degraded and Cost/Peak-Util comparison charts, and distinguishes modeled cost from financial savings.
- ML & Benchmarks displays scalar ROC/PR-AUC **only** (zero fabricated curves), highlights baseline wins honestly, shows annotated confusion matrices, inline 4-node contention SVG diagram, and seed-filterable 12-scenario table.

### Phase 9E (QA, Docker & Documentation)
- `frontend`: `npm run lint` exit 0, `npm run build` exit 0 (initial JS `< 500 kB`, zero chunk warnings), `npx vitest run --pool=threads` all green (no weakened assertions).
- `backend`: `backend\.venv\Scripts\python.exe -m pytest` all green (no regressions).
- Browser verification across all 4 routes at **`1920`, `1440`, `1280`, `768`, and `390` px** with zero horizontal overflow, zero clipped labels, zero console errors, and zero failed HTTP requests.
- Live E2E re-test: multi-tower failure → incident inspection → pause → preview → apply → verified live update → live charts → WebSocket reconnect/resync.
- Docker rebuild & runtime verified healthy on `http://127.0.0.1:8088/` with updated screenshots in `docs/screenshots/` and updated `README.md`.
- Working tree remains uncommitted on `feature/enterprise-ui-redesign` pending explicit user approval.
