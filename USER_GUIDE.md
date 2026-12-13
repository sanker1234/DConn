# DConn Complete User Guide

**Project:** DConn — Enhancing Privacy in Decentralized Bluetooth Mesh Communication Using Dynamic Identities

**Repository:** [https://github.com/sanker1234/DConn](https://github.com/sanker1234/DConn)

**Scope:** User manual for operating the interactive DConn Mesh Workbench, FastAPI research backend, Streamlit fallback dashboard, canonical datasets, and practical privacy experiments.

> [!IMPORTANT]
> **Scientific Scope Reminder:** DConn is an abstract **BLE-inspired discrete-event simulation** built with Python, `SimPy`, and `NetworkX`. It does **not** simulate physical Bluetooth Low Energy RF propagation, packet collisions, hardware MAC addresses, or BLE Resolvable Private Addresses (RPAs). Dynamic identities in DConn are simulated **application-layer epoch pseudonyms** computed via domain-separated `HMAC-SHA256`.

---

## Table of Contents

1. [Project Introduction](#1-project-introduction)
2. [Installation and Startup](#2-installation-and-startup)
3. [Experimental Scenarios B0–B3](#3-experimental-scenarios-b0b3)
4. [Main Workbench and Mesh Simulator](#4-main-workbench-and-mesh-simulator)
5. [Perspectives: Observer vs Evaluator](#5-perspectives-observer-vs-evaluator)
6. [Experiments Workspace](#6-experiments-workspace)
7. [Identity Lab Workspace](#7-identity-lab-workspace)
8. [Graph Forensics Workspace](#8-graph-forensics-workspace)
9. [Timing & Data Workspace](#9-timing--data-workspace)
10. [Metrics and Visualizations Reference](#10-metrics-and-visualizations-reference)
11. [Practical Hands-On Experiments](#11-practical-hands-on-experiments)
12. [Canonical Research Results Summary](#12-canonical-research-results-summary)
13. [Limitations, Security Boundaries & Scientific Honesty](#13-limitations-security-boundaries--scientific-honesty)
14. [Troubleshooting and FAQ](#14-troubleshooting-and-faq)
15. [Glossary of Terms](#15-glossary-of-terms)

---

## 1. Project Introduction

### What is DConn?
**DConn** is a research simulation workbench created to model, attack, measure, and visualize metadata privacy in **decentralized, infrastructureless mesh communication** (such as BLE-inspired multi-hop flooding networks used in offline campus, disaster-response, or local mesh applications).

In a decentralized mesh network:
- Devices communicate directly with nearby peers without relying on cellular towers, Wi-Fi access points, or central cloud servers.
- To forward messages across multiple hops, nodes relay flooded packets (`TTL` decrements on each hop) and optionally broadcast discovery announcements.

### Why is a Passive Global Observer a Threat?
Even when message payloads are end-to-end encrypted, an external **passive observer** listening to broadcast transmissions can still collect rich unencrypted metadata:
- Visible sender identifiers
- Message IDs and remaining Time-To-Live (`TTL`) counters
- Exact simulation timestamps (`env.now`)
- Public peer-discovery announcements

From this metadata alone, an adversary can attempt two classes of privacy attacks:
1. **Cross-Epoch Identity Correlation (Tracking):** Linking a node's visible identifier in Epoch `t` to its visible identifier in Epoch `t+1`.
2. **Topology / Graph Reconstruction:** Inferring which nodes are physically adjacent neighbours in the mesh graph.

### What DConn Demonstrates & What the Two Mechanisms Do
DConn evaluates two privacy-enhancing mechanisms individually and together across four baseline scenarios (`B0`–`B3`), while also measuring what metadata leakage **survives** those defenses:

1. **Dynamic Application-Layer Pseudonyms (`B1`, `B3`):**
   - Each node derives a deterministic, per-epoch 128-bit pseudonym token using domain-separated `HMAC-SHA256` from its per-node simulation secret, epoch number, and context string.
   - **What it defeats:** Direct visible-ID string matching across epochs (`F1 = 0.0000` in canonical results).
   - **What it does NOT defeat:** **Traffic-fingerprint correlation** (matching transmission counts, `TTL` sequences, or burst timing) when a node's traffic behavior remains distinguishable across epochs.
2. **Restricted Neighbour Disclosure (`B2`, `B3`):**
   - Replaces explicit neighbour lists (`neighbours[]`) inside periodic announcements with an unlinked **minimum-disclosure token** (`disclosure_mode = minimum_disclosure_token`).
   - **What it defeats:** Announcement-only graph reconstruction (`F1 = 0.0000` in `B2`/`B3`, down from `1.0000` in `B0`/`B1`).
   - **What it does NOT defeat:** **TTL-causality graph inference**, where an observer tracks consecutive `TTL` drops (`TTL = k` followed by `TTL = k - 1`) within the admissible hop delay window `[delay - jitter, delay + jitter + delay_padding]` across flooded messages.

> [!NOTE]
> Additional research code for **Multi-Epoch TTL-Causality Topology Pooling** (`stage6_multi_epoch_ttl_pooling` in [experiments.py](src/dconn/experiments.py) and [run_stage6_multi_epoch_ttl_pooling.py](experiments/run_stage6_multi_epoch_ttl_pooling.py)) is implemented in the Python library and tested, though its experimental output directory (`results/stage6/`) has not been generated yet.

---

## 2. Installation and Startup

All startup commands below are **local development instructions** verified against [README.md](README.md). No external database, cloud service, or API key is required.

### Prerequisites
- **Python 3.11+** (`python3 --version`)
- **Node.js 18+ and npm** (`node --version && npm --version`)
- **Git** (`git --version`)

### Step 1: Clone the Repository and Install Backend Dependencies

```bash
git clone https://github.com/sanker1234/DConn.git
cd DConn

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
```

### Step 2: Install Frontend Dependencies

```bash
cd frontend
npm install
```

### Step 3: Start the Application (Two Terminals)

**Terminal 1 — FastAPI Research Backend (port `8000`):**
```bash
cd DConn
source .venv/bin/activate
uvicorn dconn_api.app:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — React Research Workbench Frontend (port `5173`):**
```bash
cd DConn/frontend
npm run dev -- --host 127.0.0.1 --port 5173
```
Vite automatically proxies all `/api/*` requests to `http://127.0.0.1:8000` (configured in [vite.config.ts](frontend/vite.config.ts)).

### Browser URLs
- **Primary DConn Mesh Workbench:** `http://127.0.0.1:5173`
- **FastAPI Interactive OpenAPI Docs:** `http://127.0.0.1:8000/docs`

### Optional Legacy Fallback: Streamlit Dashboard
A secondary read-only/exploratory Streamlit dashboard is also included under [dashboard/](dashboard/app.py). To run it instead of (or alongside) the React frontend:
```bash
cd DConn
source .venv/bin/activate
streamlit run dashboard/app.py --server.port 8501 --server.address 127.0.0.1
```
- **Streamlit URL:** `http://127.0.0.1:8501`
- **Available Sidebar Pages:** `OVERVIEW`, `SCENARIOS`, `IDENTITY LAB`, `GRAPH LAB`, `TIMING LAB`, `RESULTS`.

### How to Verify the Application is Running
1. Open `http://127.0.0.1:5173` in Chromium, Chrome, Safari, or Firefox.
2. Check the **top-right status pill** in the global header:
   - Healthy backend shows green dot + **`API 5/5`** (meaning all 5 Stage 1 canonical datasets are verified, and the simulation engine is ready via `GET /api/v1/health`).
   - If the pill shows red **`API: OFF`**, verify Terminal 1 (`uvicorn`) is running on `127.0.0.1:8000`.
3. Optionally check `http://127.0.0.1:8000/docs` to confirm REST endpoints respond cleanly.

---

## 3. Experimental Scenarios B0–B3

DConn organizes its controlled privacy ablation study into four canonical scenarios (`B0`, `B1`, `B2`, `B3`) toggling two independent dimensions:
- **Identity Mode:** Static (`stable-node-{id}`) vs Dynamic (`HMAC-SHA256` rotating per epoch)
- **Neighbour Disclosure Policy:** Ordinary Neighbour List (`neighbours[]`) vs Restricted Minimum-Disclosure Token (`minimum_disclosure_token`)

### Scenario Breakdown

| Scenario | Label in UI | Identity Mode | Neighbour Disclosure | What the Observer Sees | Primary Attack Evaluated | Why Needed in Research |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **B0** | `Baseline` | Static (`stable-node-X`) | `ordinary_list` (`neighbours[]`) | Fixed node ID across epochs + explicit neighbour list in every announcement | Direct Same-ID correlation, Traffic correlation, Announcement-only graph, TTL-causality | **Unprotected baseline** showing total exposure of identity and topology |
| **B1** | `Dynamic Identity` | Dynamic (`HMAC-SHA256` per epoch) | `ordinary_list` (`neighbours[]`) | New 32-hex pseudonym each epoch + explicit neighbour list using current epoch pseudonyms | Direct vs Traffic correlation; Announcement graph with rotated labels | Isolates **dynamic pseudonyms alone** (`B0` vs `B1`) |
| **B2** | `Restr. Disc.` / `Restricted Disclosure` | Static (`stable-node-X`) | `minimum_disclosure_token` | Fixed node ID across epochs + opaque announcement token (no `neighbours[]`) | Announcement-only graph blocked (`F1=0`), TTL-causality leakage vs traffic tracking | Isolates **restricted disclosure alone** (`B0` vs `B2`) |
| **B3** | `Combined Privacy` | Dynamic (`HMAC-SHA256` per epoch) | `minimum_disclosure_token` | Rotating 32-hex pseudonym + opaque announcement token (no `neighbours[]`) | Residual **Traffic-Fingerprint** tracking + residual **TTL-Causality** graph leakage | Tests **full DConn defense stack** (`B0` vs `B3`, `B1` vs `B3`, `B2` vs `B3`) |

### Pairwise Comparisons to Isolate Each Mechanism
- **`B0` vs `B1`** (and **`B2` vs `B3`**): Same neighbour disclosure policy, changing only identity rotation -> isolates the impact of **dynamic application pseudonyms**.
- **`B0` vs `B2`** (and **`B1` vs `B3`**): Same identity policy, changing only announcement disclosure -> isolates the impact of **restricted neighbour disclosure**.
- **`B0` vs `B3`**: Full unmitigated baseline compared to the combined DConn configuration.

---

## 4. Main Workbench and Mesh Simulator

The application opens into a unified desktop-style workbench sharing a single persistent **Top Global Bar** (`TopGlobalBar.tsx`).

### Global Navigation & Header (`TopGlobalBar`)
- **Workspaces Tabs:**
  1. `Mesh Simulator` — Interactive 2D/2.5D/3D simulation replay, inspector, and event console
  2. `Experiments` — B0–B3 live comparison matrix, canonical CSV sweeps, Stage 4 figures, and async custom studies
  3. `Identity Lab` — Multi-epoch pseudonym swimlanes, cross-epoch attacks, static-vs-dynamic parity, and collision analysis
  4. `Graph Forensics` — Stage 1 announcement-only reconstruction vs Stage 3 TTL-causality inference (`P(v)`)
  5. `Timing & Data` — Event timestamps/latency telemetry, `δ` tolerance sensitivity sweeps, and Stage 4/Stage 1 CSV explorer
- **Authoritative Perspective Switcher:**
  - `Observer (Public)`
  - `Evaluator Truth`
  - `Compare Overlay`
  *(See [Section 5](#5-perspectives-observer-vs-evaluator) for exact differences and server-side security guarantees.)*
- **API Status Pill:** Displays `API 5/5` when connected to FastAPI or `API: OFF` on connection error.

### Mesh Simulator Toolbar (`SimulationToolbar`)
Located directly below the global header when in **Mesh Simulator**:

| Control | Range / Options | Default | Purpose |
| :--- | :--- | :--- | :--- |
| **Scenario** | `B0`, `B1`, `B2`, `B3` | `B0` | Selects identity rotation & announcement disclosure rules |
| **Nodes** | Slider `6` to `100` (step `2`) *(API supports `2–500`)* | `18` | Number of nodes in the random connected topology (`connected_watts_strogatz_graph` + extra edges) |
| **Seed** | Dropdown: `11`, `22`, `33`, `44`, `55` | `11` | Controls deterministic topology & node secrets |
| **Epoch** | Dropdown: `0`, `1`, `2`, `3`, `4` | `1` | Epoch number passed to HMAC-SHA256 pseudonym generation |
| **TTL** | Number `1` to `50` *(API supports `0–1000`)* | `10` | Initial Time-To-Live hop budget of flooded messages |
| **Jitter** | `0.00 u`, `0.20 u`, `0.45 u` | `0.0` | Timing jitter `timing_jitter` (must satisfy `0 ≤ jitter ≤ delay`) |
| **Run Sim** | Button | — | Executes `POST /api/v1/simulations` and refreshes the scoped view |
| **Dock Toggles** | `Navigator`, `Inspector`, `Event Console` | All On | Shows/hides the left, right, and bottom workbench panels |

### Interactive Topology Viewport (`MeshViewport`)
The central canvas renders the simulated topology and replay packets:
- **Projection Modes:**
  - `2D Planar` — Flat orthogonal view (`Z` elevation disabled/Flat)
  - `2.5D Iso` — Isometric layered projection *(default)*
  - `3D Orbit` — Interactive 3D orbital camera (drag to rotate/orbit, scroll to zoom)
- **Visual Elevation (`Z` selector, shown in `2.5D Iso` / `3D Orbit`):**
  - `Flat (0)` — All nodes at `z = 0`
  - `TX Activity (Synthetic)` — Raises nodes by observed transmission activity *(default in Observer)*
  - `Truth Degree (Eval)` — Raises nodes by true physical degree *(only visible in Evaluator modes)*
- **Layer Checkboxes & Camera Controls:**
  - Toggle `Links`, `Pulses` (Observer) / `Packets` (Evaluator), `Labels`, `Grid`.
  - Camera buttons: **Zoom In**, **Zoom Out**, **Reset camera**.
- **Hover Tooltip, Minimap, & Legend Bar:**
  - Hovering any node or edge shows scoped details (visible ID & broadcasts in Observer; `node-X`, true degree, and delivery timestamp in Evaluator).
  - Bottom-left shows `MeshMinimap`; bottom bar shows semantic colors (`TP` teal `#168B83`, `FP` red `#D34C55`, `FN` dashed amber `#C58A35`, `Inferred` / `Relay` blue `#356AE6`) plus an explicit disclosure note for the active `Z` elevation mode.

### Left & Right Docks: Object Navigator & Contextual Inspector
- **Object Navigator (`ObjectNavigator`):**
  - Lists **Observed Senders (`slot`)** + **Inferred Links** in Observer mode (showing `0 links inferred. N unlinked minimum-disclosure tokens observed.` in `B2`/`B3`), or **Mesh Nodes** (`SRC` / `RLY` / `DLV` / `UNR` badges) + **Graph Edges** (`TP`/`FP`/`FN`/`TRUTH`) in Evaluator modes.
  - Clicking any item highlights and inspects it.
- **Contextual Inspector (`ContextualInspector`):**
  - **`selection` tab:** Shows endpoint metadata, announcement status, adjacent links, and observed transmissions for the selected node or edge.
  - **`announcements` tab:** Lists raw sanitized announcements (visible identity, epoch, either `Neighbours (k)` or `"Minimum-disclosure (omits neighbours)"`).
  - **`telemetry` tab:** Shows **Observer Scope** counts (`Observed senders`, `Inferred links`, `Observed TXs`, `Announcements`, `Disclosure`) in Observer mode, or **Evaluator Metrics** (`Delivery ratio`, `Mean latency`, `P95 latency`, `Transmissions`, `Duplicate drops`, `TP / FP / FN`, `Graph F1`, `Jaccard`) in Evaluator mode.

### Bottom Dock: Playback Bar & Event Console (`PlaybackBar` + `EventConsole`)
- **Playback Controls:** `Run`, `Pause`, Step Back (`SkipBack`), `Step` (`SkipForward`), `Reset`, and **Speed** selector (`0.5x`, `1x`, `2x`, `4x`).
- **Scrubber & Timeline:** Slider (`0–1000`) with tick marks at distinct simulation timestamps, live readout `Sim Time: X.XXXX u`, and counters `Done · Act · Wait`. Note the reminder: **`Trace replay != physical BLE timing`** (SimPy simulation units `u` are abstract delay units, not wall-clock milliseconds).
- **Event Filters & Virtualized Table:**
  - Free-text search box (`Filter visible sender / #...` or `Filter node / sender / #...`).
  - `TTL` filter dropdown (`TTL: All` or specific observed `TTL` values).
  - Status segmented filter: `ALL`, `ACTIVE`, `DONE`, `WAIT`.
  - Clicking any row seeks playback to that event and populates the right-hand **Event Detail Tree** (which explicitly displays `Receiver Identity: Stripped in Observer (Public) perspective` in Observer mode, or `Internal Hop: node-A -> node-B` in Evaluator mode).

---

## 5. Perspectives: Observer vs Evaluator

Perspective separation is enforced **server-side** in [sanitizer.py](src/dconn_api/sanitizer.py) and [schemas.py](src/dconn_api/schemas.py) (Observer schemas enforce `extra="forbid"`). The frontend never strips secrets locally—it requests strictly scoped endpoints (`?perspective=observer` vs `evaluator_truth` / `evaluator_overlay`).

| Aspect | `Observer (Public)` | `Evaluator Truth` | `Compare Overlay` |
| :--- | :--- | :--- | :--- |
| **Intended Role** | Simulates what a passive external attacker actually captures | Ground-truth baseline of true nodes, true physical graph, and true cross-epoch identities | Attacker evaluation scoring predictions against ground truth |
| **Visible Identifiers** | Only public visible ID (`stable-node-X` or 32-char HMAC hex) and anonymized `slot` index | True `node-X` physical ID + visible pseudonym + `identity_to_node` mapping | True `node-X` physical ID + visible pseudonym + `identity_to_node` mapping |
| **Ground Truth Edges / Links** | **Never returned** (only observer-inferred edges) | True physical graph / true cross-epoch `true_links` / first-arrival tree | Overlays attacker predictions onto truth with `TP` / `FP` / `FN` labels |
| **Receiver / Hop Details** | Receiver IDs stripped from events | Full `sender -> receiver` hop & delivery timestamps | Full `sender -> receiver` hop & delivery timestamps |
| **Precision / Recall / F1 / Jaccard** | **Withheld server-side** | Shown as ground-truth baseline / continuity summary | Full attack scoring (`Precision`, `Recall`, `F1`, `Jaccard`, `TP`, `FP`, `FN`) |

### Automatic State Cleanup on Perspective Switch
Crossing the boundary between **Observer (Public)** and either **Evaluator** mode in [workbenchStore.ts](frontend/src/store/workbenchStore.ts) and [TTLForensicsPanel.tsx](frontend/src/components/workspaces/graph/TTLForensicsPanel.tsx) automatically clears incompatible selection state (`selectedEdge`, `selectedNodeId`, `graphSelectedEdge`, `graphSelectedNodeKey`, `identitySearch`, `evalEdgeFilter`, `selectedObsIndex`, resets `ttlEvalTarget` to forwarding edges, and resets `eval_degree` elevation to `synthetic_tx`) so no Evaluator label or truth selection leaks into Observer mode.

---

## 6. Experiments Workspace

Switch to **Experiments** in the top bar. The left dock (**`Experiments · Research Suite`**) provides four views:

### 6.1 Scenario Matrix (B0–B3) (`ScenarioComparisonPane.tsx`)
Runs live matched simulations across all four scenarios (`POST /api/v1/comparisons`) and, optionally, multi-epoch correlation (`Include Cross-Epoch Correlation` checkbox).
- **Inputs:** `Node Count` (`2–500`), `Seed`, `Epoch`, `TTL` (`0–1000`), `Delay`, `Jitter` (`0 ≤ jitter ≤ delay`), `Epochs` list (when correlation enabled, `2–24` unique epochs), `Tol δ`, and `Run Comparison`.
- **View Controls:** Scenario filter pills (`B0`–`B3`), matrix column group selector (`All`, `Perf & Graph`, `Correlation`), and attack selector (`Direct`, `Exact`, `Approx`) for charts/KPIs.
- **Outputs:**
  - *Evaluator modes:* Delivery ratio, Mean/P95 latency, Transmissions, Bytes, Duplicate drops, Graph Reconstruction (`P`, `R`, `F1`, `Jaccard`), plus Direct/Exact/Approx correlation metrics.
  - *Observer mode:* Disclosure mode, observed senders, inferred links, observed transmissions, announcements, and average predicted links only (no accuracy scores).
- **Deep Links & Export:** Click **`Open in Mesh Simulator`** or **`Open in Identity Lab`** on the highlighted scenario row, or export **`Export CSV`** / **`Export JSON`**.

### 6.2 Parameter Sweeps (`ParameterSweepPane.tsx`)
Explores precomputed **Stage 1 canonical CSV results** (`5/5` datasets loaded via `GET /api/v1/datasets/{key}`).
- **Domain Toggle:** `Identity Correlation` (`correlation_study_summary.csv` / `correlation_study_seed_means.csv`) vs `Graph Reconstruction` (`graph_reconstruction_study_summary.csv` / `graph_reconstruction_study_runs.csv`).
- **Granularity Toggle:** `Mean Summary` vs `Per-Seed Matrix` (automatically switches to `Per-Seed Matrix` if a specific seed is chosen).
- **Filters:** `Scenario` (`ALL`, `B0`–`B3`), `Nodes` (`ALL`, `10`, `50`, `100`), `Seed` (`ALL`, `11`–`55`), `Jitter`, and `Attack`.
- **Charts, Pagination & Export:** Interactive `GroupedBarChart` / `MultiLineChart`, `pageSize` selector + Next/Prev pagination, and CSV/JSON download.

### 6.3 Stage 4 Benchmarks (`Stage4GalleryPane.tsx`)
Visualizes the precomputed Stage 4 canonical datasets and official publication PNG figures (`GET /api/v1/stage4/figures`).
- **Interactive Controls:** Select `Node Count` (`selectedN`), `Timing Jitter` (`selectedJitter`), and toggle line charts between **Workload Correlation** (`workload`) vs **TTL-Causality Inference** (`ttl`).
- **Official Stage 4 Figures Gallery (5 PNGs):**
  1. `attack_overview_b0_to_b3.png` — End-to-end overview across `B0–B3`
  2. `workload_correlation_by_size.png` — Stationary vs `varying_sources` across `N=10, 50, 100`
  3. `workload_tolerance_sensitivity.png` — Tolerance `δ` sensitivity in `B3`
  4. `ttl_inference_targets_comparison.png` — Target 1 (Forwarding) vs Target 2 (Physical) across modes in `B3`
  5. `ttl_ambiguity_diagnostics.png` — Mean `|P(v)|` and unique-candidate event fraction across `N` and `M`
- **Zoom Modal:** Click any figure to open a full-screen lightbox zoom view (press `Escape` or click `Close` to exit).

### 6.4 Custom Studies (`CustomStudiesPane.tsx`)
Launches asynchronous multi-parameter correlation sweeps via background worker (`POST /api/v1/studies/custom`) and saves isolated artifacts under `results/processed/custom_runs/` (never overwriting canonical `results/`).
- **Grid & Limits:** Specify comma-separated `Node counts` (max `12` unique values in `2–500`), `Seeds` (max `20`), `Timing jitters` (max `12`, `0 ≤ jitter ≤ delay`), `Epochs` (`2–24` unique non-negative ints), `TTL`, `Delay`, and `Tol δ`.
- **API Safety Cap:** Live indicator shows **`Grid {X}/60`**, matching the Phase 5A backend cap of **`60` total grid points** (`len(node_counts) × len(seeds) × len(timing_jitters) ≤ 60`).
- **Job Polling & Error Hygiene:** Polls `GET /api/v1/studies/jobs/{job_id}` while `queued` or `running`, and automatically stops on `completed`, `failed`, or HTTP errors (`404` / evicted job), showing a dismissible status banner.
- **Inspection & Comparison:** Select any saved run from the history dropdown, optionally pick **`Compare Run B`** for a side-by-side `B0–B3` delta table and grouped bar chart, switch between `Summary` and paginated `Transitions` tabs, and filter by `Scenario` or `Seed`.

---

## 7. Identity Lab Workspace

Switch to **Identity Lab** (`IdentityInvestigationWorkspace.tsx`) to examine cross-epoch pseudonym rotation and adversary linking attacks (`POST /api/v1/identity/investigations`).

### 7.1 Configuration Strip & Subbar
- **Graph Group:** `Scenario` (`B0`–`B3`), `Nodes` (`2–500`), `Seed`.
- **Epochs & Workload Group:** `Epochs` (comma-separated, `2` to `24` unique epochs), `TTL` (`0–1000`), **`Sim Ep X`** button (opens the active epoch in Mesh Simulator).
- **Timing & Correlation Group:** `Delay`, `Jitter` (`0 ≤ jitter ≤ delay`), `Tol δ` (`timing_tolerance ≥ 0`).
- **Actions:** `Export CSV`, `Export JSON`, and **`Run Investigation`**.
- **Subbar:**
  - In `Observer (Public)` and `Compare Overlay`: Attack selector **`Direct Same-ID`** | **`Exact Traffic Fingerprint`** | **`Approx. Traffic Fingerprint`**; Compare Overlay adds **`Show missed true links (FN)`**.
  - In `Evaluator Truth`: Hides attack selector and shows `"Ground-Truth Continuity (true_links) · Switch to Compare Overlay to inspect attack scores"`.
  - **Search Box:** Placeholder adapts to perspective (`Search visible identity or chain...` in Observer vs `Search visible identity or node...` in Evaluator).
  - **Scientific Caveat Banner:** Clarifies that `B1`/`B3` rotate application-layer `HMAC-SHA256` pseudonyms—not BLE MAC/RPAs—and break direct ID matching rather than distinguishable traffic bursts.

### 7.2 Cross-Epoch Swimlane Matrix
- Displays rows as **Obs. Chain** (in Observer mode, grouped greedily from visible candidate links) or **True Node** (`node-0`, `node-1`, … in Evaluator modes) across **EPOCH 0, EPOCH 1, ...** columns.
- Toggle **`Compact` / `Expanded`** lane density.
- Each epoch cell renders a clickable identity chip (`shortIdentityChip` + `tx:N`).
- **SVG Transition Connectors:**
  - `Observer (Public)`: Blue (`#356AE6`) predicted candidate links.
  - `Evaluator Truth`: Blue (`#356AE6`) actual `true_links` continuity across epochs.
  - `Compare Overlay`: Teal (`#168B83`) = `TP`, Red (`#D34C55`) = `FP`, Dashed Amber (`#C58A35`) = `FN` (missed true link, toggleable).

### 7.3 Lower Analysis Tabs (4 Tabs)
1. **`Transition Attack Summary` / `Ground-Truth Summary`:** Per-epoch-pair table showing candidate counts (Observer), `TP`/`FP`/`FN` + `P`/`R`/`F1` + macro KPIs (Compare Overlay), or `Rotated IDs` vs `Static IDs` (Evaluator Truth).
2. **`Match Links (Ep a->b)` / `True Links (Ep a->b)`:** Filterable list (`ALL`, `TP`, `FP`, `FN` in Compare Overlay) of every link in the selected epoch transition; clicking any row scrolls to and highlights that pair in the swimlanes.
3. **`Static vs Dynamic (B0/B1 or B2/B3)` (`IdentityComparisonPanel.tsx`):** Fetches the exact paired static/dynamic scenario (`B0↔B1` or `B2↔B3`) under identical parameters (`N`, `seed`, `epochs`, `ttl`, `delay`, `jitter`, `δ`) and displays side-by-side absolute metrics and signed deltas (`Dyn − Stat`).
4. **`Collisions (Ep X)` (`IdentityCollisionPanel.tsx`):** Analyzes signature collisions within any selected epoch using two grouping modes:
   - `Exact (TX · TTL · Times)` (exact burst count, TTL sequence, and timestamps)
   - `Interval Structure (TX · TTL · Δt)` (burst count, TTL sequence, and inter-transmission intervals)
   - Reports KPIs: `Distinct Groups`, `Singleton (Size=1)`, `Collision Groups (Size≥2)`, identities in collisions, max/distribution group sizes, and clickable chips. Explains explicitly that **anonymity-set size is a descriptive collision-group count, not a probability of anonymity or formal privacy guarantee**.

### 7.4 Right Dock: Identity Inspector (`IdentityInspectorPanel.tsx`)
Clicking any identity chip opens detailed evidence on the right:
- **`Reveal full IDs` / truncated ID** toggle (`visible_id` vs compact prefix/suffix, never revealing secrets or HMAC keys).
- **Signature & Event Evidence:** `tx_count`, `ttl_sequence`, exact timestamps, and observed events (`message_id`, `time`, `ttl`).
- **Epoch History:** Per-node **`Epoch 0 → Epoch 1 → ...`** continuity list (True Node history with rotated/unchanged indicator in Evaluator modes; Observer-inferred chain history in Observer mode). Clicking an epoch entry jumps directly to that chip.
- **Adjacent-Epoch Interval & Tolerance Comparison:** Compares timestamps and `Δt` sequences between the selected identity and candidate/truth counterparts against `Tol δ`, showing exact diffs and pass/fail checks.

---

## 8. Graph Forensics Workspace

Switch to **Graph Forensics** (`GraphForensicsWorkspace.tsx`). A compact top toggle bar (`GRAPH ATTACK MODE`) lets you switch between two distinct topology reconstruction mechanisms (carrying shared parameters like `scenario`, `node_count`, `seed`, `epoch`, `ttl`, `delay`, `jitter`, and `extra_edge_probability` between them, clamping `node_count` to `100` when entering TTL-Causality):

### 8.1 Mode 1: Announcement-Only — Stage 1
Evaluates topology inference solely from explicit `neighbours[]` lists in node announcements (`POST /api/v1/simulations` + `POST /api/v1/comparisons`):
- **Configuration Strip:** `Scenario` (`B0`–`B3`), `Nodes` (`2–500`), `Seed`, `Epoch`, `TTL`, `Delay`, `Jitter`, `Extra Edge P` (`0.0–1.0`), plus **`Run Graph Analysis`** and **`Open in Simulator`**.
- **Interactive SVG Canvas:** White node cards with light slate borders and dot-grid background (`Light Research Studio` palette), legend bar, mouse-wheel zoom, **Zoom In / Zoom Out / Reset** buttons with live `%` readout, drag-to-pan on empty background, and keyboard selection (`Tab`, `Enter` / `Space` on nodes and edges).
- **Left Browser & Search:** Switch between `Edges` and `Nodes`, filter by `ALL` / `TP` / `FP` / `FN` (Evaluator) or `Inferred` (Observer), and search by ID or node number.
- **Right Structured Inspector & B0–B3 Comparison:** Shows structured key-value **Announcement Evidence** (never raw JSON dumps: disclosure flags `A lists B` / `B lists A`, epoch, protocol token) alongside a 4-row `B0–B3` announcement reconstruction summary (`Precision`, `Recall`, `F1`, `Jaccard` in Evaluator; inferred link counts in Observer).

### 8.2 Mode 2: TTL-Causality — Stage 3 (`TTLForensicsPanel.tsx`)
Evaluates passive causal parent inference (`POST /api/v1/ttl-inference`), demonstrating why topology metadata still leaks in `B2`/`B3` even when announcements omit all neighbours.

#### Configuration Panel (`TTLConfigurationPanel.tsx` — 14 Parameters)
Organized into 4 logical groups:
1. **Graph:** `Scenario` (`B0`–`B3`), `Nodes` (`2–100`), `Seed`, `Epoch`, `Extra Edge P` (`0.0–1.0`).
2. **Workload:** `Messages` (`1–12` burst messages per run, `num_messages`), `TTL` (`0–1000`).
3. **Timing:** `Delay` (`transmission_delay ≥ 0`), `Jitter` (`0 ≤ jitter ≤ delay`), `Padding` (`delay_padding ≥ 0`).
4. **Seeds & Inference:** `Timing Seed` (default `1000`), `Workload Seed` (default `2000`), `Inference Mode`:
   - `unique_candidate_only (|P(v)| = 1)`
   - `ambiguity_bounded (1 ≤ |P(v)| ≤ K)` — enables **`K Max Parents`** numeric input (`≥ 1`, default `2`)
   - `all_candidates (|P(v)| ≥ 1)`
- Click **`Run TTL Inference`** to compute all four `B0–B3` scenarios under identical graph/timing/workload seeds.

#### Observation Filter Bar & TTL Inference Browser
- **Event Filter Pills:** `All Observations`, `Unique (|P|=1)`, `Ambiguous (|P|>=2)`, `Zero Parent (P=0)`, plus search input and **`Clear Edge Filter`** when an edge is selected.
- **3-Tab Browser (`Edges`, `Events`, `Nodes`):**
  - `Edges` tab shows inferred edges (with `s=<support> w=<fractional_weight>` and `UNQ`/`AMB` in Observer or `TP`/`FP`/`FN` in Evaluator; Evaluator adds `ALL`/`TP`/`FP`/`FN` sub-filters).
  - `Events` tab displays a clear **Scope Substrip**: when an edge is selected, it explicitly distinguishes **`Edge support: N obs`** (total supporting observations for the selected edge) from **`Filter: <name> · Shown: M`** (visible observations matching the active event filter), with a one-click **`Show All`** button and clear empty state if `M = 0`.
  - `Nodes` tab lists nodes (`P=0` unparented nodes are styled in muted slate).

#### TTL-Causality Candidate SVG Canvas (`TTLCandidateGraph.tsx`)
- Header shows scenario, node count, epoch, inference mode, Target label (`Observer Candidate` vs `Target 1 · Forwarding` / `Target 2 · Physical`), causal delay window `Δt ∈ [min_delay, max_delay]u`, live zoom `%`, and `+` / `-` / `Reset` controls.
- Supports wheel zoom, background drag-pan, hover highlighting, and `Enter`/`Space` keyboard selection.
- **Color Semantics:**
  - Unique candidate (`|P(v)| = 1`): Teal (`#168B83`)
  - Ambiguous candidate (`|P(v)| ≥ 2`): Blue (`#356AE6`)
  - False Positive (Evaluator overlay): Red (`#D34C55`)
  - False Negative (Evaluator overlay): Dashed Amber (`#C58A35`)
  - Selected edge: High-contrast amber/brown border/stroke
  - Zero-parent node: Muted slate

#### TTL Observation Inspector & B0–B3 Matrix (`TTLObservationInspector.tsx` & `TTLEvaluatorComparison.tsx`)
- **Candidate Edge Evidence:** Clickable `Endpoint A` / `Endpoint B` buttons, **Support Count**, **Fractional Weight**, explicit caveat that **`1/|P(v)|` fractional weight is an ambiguity metric, not a statistical probability of physical adjacency**, and clickable list of **Supporting Child Observations**.
- **Child Observation `P(v)`:** Shows `Message ID`, child `TTL` & time, and clickable **`P(v)` candidate parent chips** that navigate to that parent node (in Evaluator modes, also indicates `true_first_arrival_parent` where applicable).
- **Target 1 vs Target 2 Selector (Evaluator modes):** Switch live between **`Target 1: First-Arrival Forwarding`** (`first_arrival_forwarding_edges`) and **`Target 2: Physical Graph`** (`physical_graph_edges`) while viewing compact KPI tiles (`TP`/`FP`/`FN`, `Precision`/`Recall`, `F1`/`Jaccard`), the secondary target's `F1`/`Jaccard`, and `Announcement-Only F1/J`.
- **Observer-Side TTL Ambiguity Diagnostics:** Metric tiles for `Evaluated Events`, `Mean / Max |P(v)|`, `Unique (|P|=1)`, `Ambiguous / P=0`, `Delay Window`, and `Candidate Edges`.
- **Bottom Comparison Matrix (`B0–B3 TTL vs. Announcement`):** Shows all four `B0–B3` rows side by side (clicking any row switches the active scenario view) and confirms that while `B2`/`B3` eliminate announcement-only links (`F1 = 0.0000`), TTL-causality retains identical candidate leakage across `B0–B3`.

---

## 9. Timing & Data Workspace

Switch to **Timing & Data** (`TimingDataWorkspace.tsx`). The left dock lists **3 Analysis Modes** plus a **Timing Model Definitions** reference box (`Clock Domain: SimPy env.now`, `Physical Radio: Not modeled (BLE N/A)`, `Jitter Constraint: 0 ≤ jitter ≤ delay`, plus active Simulator playback speed).

### 9.1 Timing Telemetry & Intervals (`TimingTelemetryPane.tsx`)
- **Controls:** `Scenario` (`B0`–`B3`), `Nodes` (`2–500`), `Seed`, `Epochs` (`2–24`), `TTL`, `Delay`, `Jitter`, `Tol δ`, and `Run Telemetry`.
- **Observer Perspective:** Inspects recorded transmission timestamps (`env.now`) and inter-transmission intervals `Δt` via bucketed histograms and a searchable, paginated event log (CSV/JSON exportable). Evaluator simulation endpoints are **never requested** in Observer mode.
- **Evaluator Perspectives:** Adds first-delivery latency metrics (`Delivery Ratio`, `Mean Latency`, `P95 Latency`, `Duplicate Drops`) and a per-node latency distribution histogram alongside the observer telemetry.

### 9.2 Timing-Tolerance Sweeps (`TimingSweepPane.tsx`)
Executes a synchronous sweep across multiple timing tolerances `δ` (`POST /api/v1/timing/sweeps`) comparing **`B3` (Combined Privacy)** and **`B0` (Baseline)**:
- **Inputs:** `Nodes` (`2–500`), `Seed`, `Jitter` (`0 ≤ jitter ≤ delay`), `Delay`, `TTL`, `Epochs` (`2–24`), and comma-separated `Tolerances` (`1` to `32` non-negative floats, default `0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.45, 0.6, 0.8`).
- **Visualization:** Multi-line F1 curve across `δ` (`B3 Approx F1`, `B3 Exact F1`, `B3 Direct F1`, plus `B0`) + results table with optional **`Show raw unrounded`** toggle and CSV/JSON export.
- **Critical Interpretation Note:** In the Stage 1/3 single-epoch flooding engine (`IdentityInvestigation`), every node broadcasts its buffered message once inside an epoch so intra-identity intervals are often `Δt = 0`. In Stage 4's multi-message (`M=6`) stationary/varying workload model, varying inter-transmission bursts makes `approximate_message_aware` F1 genuinely sensitive to `timing_jitter` and `δ`. See [Section 13](#13-limitations-security-boundaries--scientific-honesty).

### 9.3 Stage 4 & CSV Explorer (`DataExplorerPane.tsx`)
Read-only paginated browser for every canonical research CSV stored in `results/`:
- **Archive Switch:**
  - **`Stage 4`** (6 files): `workload_correlation_summary.csv`, `workload_correlation_seed_means.csv`, `workload_correlation_transitions.csv`, `ttl_inference_summary.csv`, `ttl_inference_seed_means.csv`, `ttl_inference_runs.csv`.
  - **`Canonical`** (Stage 1, 5 files): `correlation_study_summary.csv`, `correlation_study_seed_means.csv`, `correlation_study_transitions.csv`, `graph_reconstruction_study_summary.csv`, `graph_reconstruction_study_runs.csv`.
- **Dynamic Filters & Table Controls:** Filter dynamically by `Scenario`, `Nodes`, `Regime`, `Seed`, `Jitter`, `Messages`, `Attack`, `Method`, `Mode`, `Target`, and free-text `Search`; toggle raw floating-point precision; paginate (`First`, `Prev`, `Next`, `Last`, `pageSize` selector) across thousands of rows without lag; and export filtered rows as CSV or JSON.

---

## 10. Metrics and Visualizations Reference

### Classification & Graph/Identity Evaluation Metrics
Let $T$ be the set of ground-truth pairs (either true cross-epoch identity links or true graph edges) and $P$ be the set of attacker-predicted pairs:
- **True Positive ($\text{TP}$):** $|P \cap T|$ — predicted link/edge that actually exists in ground truth.
- **False Positive ($\text{FP}$):** $|P \setminus T|$ — predicted link/edge that does **not** exist in ground truth (false match).
- **False Negative ($\text{FN}$):** $|T \setminus P|$ — true link/edge missed by the attacker.
- **Precision:**
  $$\text{Precision} = \frac{\text{TP}}{\text{TP} + \text{FP}}$$
  *(Zero when $\text{TP} + \text{FP} = 0$.)* Fraction of attacker predictions that are correct.
- **Recall:**
  $$\text{Recall} = \frac{\text{TP}}{\text{TP} + \text{FN}}$$
  *(Zero when $\text{TP} + \text{FN} = 0$.)* Fraction of ground truth links successfully uncovered by the attacker.
- **F1 Score:**
  $$\text{F1} = \frac{2 \cdot \text{Precision} \cdot \text{Recall}}{\text{Precision} + \text{Recall}} = \frac{2\,\text{TP}}{2\,\text{TP} + \text{FP} + \text{FN}}$$
  Harmonic mean of Precision and Recall.
- **Jaccard Similarity:**
  $$\text{Jaccard} = \frac{|P \cap T|}{|P \cup T|} = \frac{\text{TP}}{\text{TP} + \text{FP} + \text{FN}}$$
  Strict set-overlap ratio between predicted and true edges (`0.0` = no overlap, `1.0` = exact match).

#### Worked Example (How `all_candidates` Gets High Recall but Low Precision)
Suppose a true forwarding tree has $|T| = 10$ edges. Suppose an observer using `all_candidates` infers $40$ candidate edges: $9$ are true ($\text{TP} = 9$), $31$ are spurious ($\text{FP} = 31$), and only $1$ true edge was missed ($\text{FN} = 1$):
- $\text{Precision} = \frac{9}{9 + 31} = \frac{9}{40} = 0.2250$
- $\text{Recall} = \frac{9}{9 + 1} = \frac{9}{10} = 0.9000$
- $\text{F1} = \frac{2 \cdot 0.2250 \cdot 0.9000}{0.2250 + 0.9000} = 0.3600$
- $\text{Jaccard} = \frac{9}{9 + 31 + 1} = \frac{9}{41} = 0.2195$

This illustrates why Stage 4 evaluates Precision, Recall, F1, and Jaccard together rather than Recall alone.

### Mesh Performance Metrics
- **Delivery Ratio:** $\frac{\text{delivered nodes}}{N}$ — fraction of network nodes that received the flooded message.
- **Mean / P95 Latency:** Mean and 95th percentile time from source transmission to first delivery at reached nodes (in SimPy time units `u`).
- **Transmission Overhead & Duplicate Drops:** Total radio broadcast events simulated vs redundant message receptions dropped via per-node seen-message deduplication.

### TTL-Causality & Collision Metrics
- **Candidate Parent Set $P(v)$:** For a child transmission event of message $m$ with $\text{TTL} = t$ at time $\tau_v$, the set of observed transmissions of the **same message $m$** with $\text{TTL} = t + 1$ whose timestamp $\tau_u$ satisfies:
  $$\tau_v - \tau_u \in [\text{delay} - \text{jitter},\; \text{delay} + \text{jitter} + \text{delay\_padding}]$$
- **Unique-Candidate Fraction:** Fraction of evaluated child events where $|P(v)| = 1$.
- **Support Count $s(u,v)$:** Number of distinct child observations whose emitted candidate edge connects $u$ and $v$.
- **Fractional Weight $w(u,v)$:** Accumulated $\sum \frac{1}{|P(v)|}$ over supporting observations. *Interpretation:* An **ambiguity-discounted evidence score** (`1.0` per unique-candidate event, `0.5` per size-2 ambiguous event, etc.), **not** a calibrated probability that $(u,v)$ is a physical edge.
- **Anonymity-Set / Collision Group Size:** Number of visible identities within a single epoch sharing an identical traffic signature `(tx_count, ttl_sequence, timestamps)` or `(tx_count, ttl_sequence, Δt intervals)`.

### Visual Legend & Color Semantics
Across `Mesh Simulator`, `Identity Lab`, and `Graph Forensics`:
- **Teal (`#168B83`):** True Positive (`TP`), Unique TTL candidate (`|P(v)| = 1`), Source node (Evaluator Simulator)
- **Blue (`#356AE6`):** Primary active focus, Observer candidate link, Ambiguous TTL candidate (`|P(v)| ≥ 2`), Ground-truth link (`Evaluator Truth` Identity Lab)
- **Red (`#D34C55`):** False Positive (`FP`), Direct Same-ID failure/warning chart series, errors
- **Amber (`#C58A35`):** False Negative (`FN`, often dashed), Ambiguity warnings, Selected TTL edge contrast
- **Muted Slate (`#64748B` / `#94A3B8`):** Supporting context, unreached nodes, zero-parent (`P=0`) nodes

---

## 11. Practical Hands-On Experiments

Each guided experiment below uses verified UI controls and parameters.

### Experiment 1: Baseline Flooding & Announcement Reconstruction (`B0`)
1. Open **Mesh Simulator** -> set `Scenario = B0`, `Nodes = 18`, `Seed = 11`, `Epoch = 1`, `TTL = 10`, `Jitter = 0.00 u` -> click **Run Sim**.
2. Switch perspective in the top bar between **Observer (Public)** and **Compare Overlay**.
3. Open **Inspector -> `telemetry`** and **`announcements`**.
4. **Expected observation:** In `B0`, announcements contain explicit `neighbours[]`. In **Compare Overlay**, Observer's reconstructed edges closely match truth (`Graph F1 = 1.0000` when connected nodes broadcast their lists).

### Experiment 2: Dynamic Identities Break Direct ID Correlation (`B0` vs `B1`)
1. Open **Identity Lab** -> set `Scenario = B0`, `Nodes = 14`, `Seed = 11`, `Epochs = 0, 1, 2, 3, 4`, `Jitter = 0.0`, click **Run Investigation**. Set top perspective to **Compare Overlay** and attack to **Direct Same-ID**.
2. Record Macro `F1` (`1.0000` for stationary static IDs across epochs).
3. Change `Scenario` to `B1` (`Dynamic Identity`) keeping all other fields identical -> click **Run Investigation**.
4. **Expected observation:** Under **Direct Same-ID**, `TP = 0`, `Precision/Recall/F1 = 0.0000`, because `stable-node-X` was replaced by unlinkable epoch HMAC-SHA256 pseudonyms (`shortIdentityChip` changes every column).

### Experiment 3: Traffic Fingerprinting Still Succeeds Under Zero Jitter
1. Continuing in **Identity Lab** on `B1` (or `B3`) with `Jitter = 0.0` and **Compare Overlay**, click **Exact Traffic Fingerprint**.
2. Alternatively check the lower tab **`Static vs Dynamic (B2/B3)`**.
3. **Expected observation:** Even though direct ID matching fails (`F1 = 0.0000`), nodes with distinct `(tx_count, ttl_sequence, timestamps)` are re-linked across epochs (`F1 > 0`, matching `Exact Traffic` behavior in Stage 1 where `B1` and `B3` yield identical correlation accuracy as `B0` and `B2`).

### Experiment 4: Timing Jitter & Tolerance Sensitivity
1. Open **Timing & Data -> Timing-Tolerance Sweeps**.
2. Compare `Nodes = 30`, `Seed = 11`, `Jitter = 0.2`, `Delay = 1.0`, `Epochs = 0, 1, 2, 3, 4`, `Tolerances = 0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.45, 0.6, 0.8`.
3. **What to look for:** Notice that on the **Stage 1/3 single-message-per-epoch sweep**, `Exact Traffic` degrades under `jitter=0.2`, while `Approx. Traffic` behavior reflects the current engine's burst structure (see [Section 13](#13-limitations-security-boundaries--scientific-honesty) on `Δt=0`). Next, compare against Stage 4's multi-message workload sweep in **Experiments -> Stage 4 Benchmarks** (`Workload` view), where `stationary` `B3` at `N=50, jitter=0.2` rises cleanly with tolerance: `F1 = 0.0000` (`δ=0.05`) -> `0.1222` (`δ=0.25`) -> `0.5748` (`δ=0.45`).

### Experiment 5: Varying Sources Reduce Multi-Message Correlation
1. Open **Experiments -> Stage 4 Benchmarks** (or **Timing & Data -> Stage 4 & CSV Explorer** -> `workload_correlation_summary.csv`).
2. Compare `workload_regime = stationary` vs `varying_sources` for `Scenario = B3`, `node_count = 50`, `attack = approximate_message_aware` (`δ = 0.45`).
3. **Expected observation:** Changing source node sets across epochs reduces multi-message correlation dramatically—at `N=50`, `stationary` achieves `F1 = 0.9557` (`j=0.0`) and `0.5748` (`j=0.2`), whereas `varying_sources` drops to `0.0185` (`j=0.0`) and `0.0038` (`j=0.2`).

### Experiment 6: Restricted Neighbour Disclosure Blocks Announcement-Only Attacks
1. Open **Graph Forensics**, select **`Announcement-Only — Stage 1`**, set top perspective to **Compare Overlay**.
2. Run with `Scenario = B0` (`Nodes = 16, Seed = 11`). Look at the bottom **B0–B3 Comparison** table and **Object Browser**.
3. Switch `Scenario` to `B2` or `B3` -> click **Run Graph Analysis**.
4. **Expected observation:** In `B0` and `B1`, announcement F1 is `1.0000`. In `B2` and `B3`, explicit `neighbours[]` lists are omitted (`minimum_disclosure_token`), so Observer infers `0` links (`FN` covers all true edges, Announcement F1 = `0.0000`).

### Experiment 7: TTL-Causality Graph Inference in `B3`
1. In **Graph Forensics**, switch top toggle to **`TTL-Causality — Stage 3`**.
2. Use defaults (`Scenario = B3`, `Nodes = 16`, `Seed = 11`, `Epoch = 1`, `Messages = 6`, `TTL = 10`, `Delay = 1.0`, `Jitter = 0.2`, `Padding = 0.0`, `Mode = unique_candidate_only`) -> click **Run TTL Inference**.
3. **Expected observation:** Although `B3` blocks announcement-only reconstruction (`Ann. F1 = 0.0000`), the observer still recovers causal edges (`TP` teal links in Compare Overlay; `B0–B3` matrix shows identical TTL leakage across all four scenarios!).

### Experiment 8: Target 1 vs Target 2 Comparison
1. Stay in **Graph Forensics -> TTL-Causality** in **Compare Overlay** (`B3`, `Messages = 6`, `Jitter = 0.2`).
2. In the right **TTL Observation Inspector**, locate **`Evaluation Target`** and toggle between **`Target 1: First-Arrival Forwarding`** and **`Target 2: Physical Graph`**.
3. **Expected observation:** `Target 1` (tree edges actually used by first-arrival flooding) achieves noticeably higher `Precision` and `F1` than `Target 2` (all physical edges, including alternate/mesh chords on which later duplicate floods were dropped). Look at the **B0–B3 Matrix** columns **`T1 Forward`** vs **`T2 Physical`**.

### Experiment 9: Inference Mode Trade-offs (`unique` vs `K=2` vs `all_candidates`)
1. In **Graph Forensics -> TTL-Causality** (`B3`, `Nodes = 16`, `Messages = 6`, `Jitter = 0.2`, **Compare Overlay**):
2. Run once with `unique_candidate_only (|P(v)| = 1)`. Note candidate edges, `Precision`, `Recall`, and `F1`.
3. Switch mode to `ambiguity_bounded (1 ≤ |P(v)| ≤ K)` with `K Max Parents = 2` and run.
4. Switch mode to `all_candidates (|P(v)| ≥ 1)` and run (`K` field disables showing `∞`).
5. **Expected observation:** Moving from `unique_candidate_only` -> `ambiguity_bounded (K=2)` -> `all_candidates` widens `Recall` sharply while adding `FP` candidate edges that sharply lower `Precision` (and `all_candidates` F1 drops below `K=2`). Click an ambiguous blue edge and inspect its `Support Count` vs `Fractional Weight`.

### Experiment 10: Signature Collision & Anonymity-Set Inspection
1. Open **Identity Lab** -> run `B1` (`Nodes = 14`, `Seed = 11`, `Jitter = 0.2`).
2. Click the lower tab **`Collisions (Ep 0)`**.
3. Toggle between **`Exact (TX · TTL · Times)`** and **`Interval Structure (TX · TTL · Δt)`**.
4. **Expected observation:** Nodes with identical burst profiles group into collision sets (`Size ≥ 2`); singletons (`Size = 1`) are structurally distinguishable by signature alone. Click any chip in a collision group to inspect its timestamps in the right inspector.

### Experiment 11: Running & Exporting a Custom Study
1. Open **Experiments -> Custom Studies**.
2. Set `Node counts = 10, 16`, `Seeds = 11, 22`, `Timing jitters = 0.0, 0.2`, `Epochs = 0, 1, 2, 3, 4`, `TTL = 10`, `Delay = 1.0`, `Tol δ = 0.45` (confirm `Grid 8/60`).
3. Click **`Run Custom Study`** and watch the progress bar advance to `completed` (persisted under `results/processed/custom_runs/custom_correlation_*`).
4. Select the new run, switch between `Summary` and `Transitions`, try **`Compare Run B`**, and click **`Export CSV`** or **`Export JSON`**.

### Experiment 12: Verifying Observer vs Evaluator Security Isolation
1. Select **`Observer (Public)`** in the top global bar.
2. Inspect **Mesh Simulator** (Event Detail Tree shows `Receiver Identity: Stripped`), **Identity Lab** (lanes show `Obs. Chain`, macro KPIs show `withheld server-side`), and **Graph Forensics** (only `slot` pseudonyms, zero `TP`/`FP`/`FN`, Target toggle hidden).
3. Switch to **Compare Overlay**, select a `node-X` or `FP` edge, type `node-` into **Identity Lab** search, then switch back to **`Observer (Public)`**.
4. **Expected observation:** Incompatible evaluator selections and `node-` search queries clear immediately on boundary transition, and inspecting network requests in `http://127.0.0.1:8000/docs` or browser DevTools confirms `?perspective=observer` responses never include `identity_to_node`, `ground_truth_edges`, or evaluator accuracy metrics.

---

## 12. Canonical Research Results Summary

All numbers below are directly verified from canonical CSV files in [results/](results/) and [results/stage4/](results/stage4/). All 23 canonical CSV/PNG artifacts are indexed with SHA-256 checksums under [results/provenance/index.json](results/provenance/index.json) (verifiable via `.venv/bin/python -m dconn_api.services.provenance --check --root .`).

### Stage 1 Canonical Findings
- **Identity Correlation (`results/correlation_study_summary.csv`):**
  - Dynamic pseudonyms (`B1`, `B3`) reduce **Direct Same-ID** correlation F1 from `1.0000` (`B0`, `B2`) to **`0.0000`**.
  - **Exact Traffic Fingerprint** F1 in **`B3`** at `timing_jitter = 0.0` remains non-zero across sizes (`0.6532` at `N=10`, `0.2986` at `N=50`, `0.2347` at `N=100`), identical to `B0` because traffic metadata is unaffected by pseudonym rotation.
- **Announcement-Only Graph Reconstruction (`results/graph_reconstruction_study_summary.csv`):**
  - `B0` and `B1` (`ordinary_list`): `F1 = 1.0000` across tested scales.
  - `B2` and `B3` (`minimum_disclosure_token`): `F1 = 0.0000` (`0` edges inferred from announcements).

### Stage 4 Multi-Message Workload & TTL-Causality Findings
- **Multi-Message Workload Correlation (`results/stage4/workload_correlation_summary.csv`, `B3`, `N=50`):**
  - **Stationary sources (`jitter = 0.0`):** `exact_message_aware` F1 = **`0.9732`**.
  - **Stationary sources (`jitter = 0.2`):** `exact_message_aware` drops to **`0.0000`**, while `approximate_message_aware` recovers as tolerance `δ` increases: **`0.0000`** (`δ=0.05`) -> **`0.1222`** (`δ=0.25`) -> **`0.5748`** (`δ=0.45`).
  - **Varying sources (`δ = 0.45`):** `approximate_message_aware` drops sharply to **`0.0185`** (`jitter=0.0`) and **`0.0038`** (`jitter=0.2`), showing that changing active source traffic patterns weakens cross-epoch burst linkage.
- **Two-Target TTL-Causality Inference (`results/stage4/ttl_inference_summary.csv`, `B3`, `N=50`, `M=6`, `jitter=0.2`):**
  - **`announcement_only`:** `F1 = 1.0000` (`B0`, `B1`) -> **`0.0000`** (`B2`, `B3`).
  - **`unique_candidate_only`:** Target 1 (First-Arrival Forwarding) `F1 = 0.4829` | Target 2 (Physical Graph) `F1 = 0.3978`.
  - **`ambiguity_bounded (K=2)`:** Target 1 `F1 = 0.5489` | Target 2 `F1 = 0.4664`.
  - **`all_candidates`:** Target 1 `F1 = 0.2940` | Target 2 `F1 = 0.3379` (high Recall `0.9322` against physical edges, but low Precision `0.2065` from `999.4` candidate edges vs `221.4` true edges).
  - Crucially, TTL-causality inference precision, recall, F1, and Jaccard are **uniform across `B0`–`B3`**, because `B1`/`B3` rotate IDs *between* epochs (not within an epoch's flood) and `B2`/`B3` only scrub announcements.

---

## 13. Limitations, Security Boundaries & Scientific Honesty

Read [docs/limitations.md](docs/limitations.md) and [docs/results-interpretation.md](docs/results-interpretation.md) for the full audit. Key boundaries every user and evaluator should keep in mind:

1. **Abstract Simulation, Not Physical BLE Hardware:** `SimPy` + `NetworkX` does not model BLE physical channels, interference, packet loss, MTU fragmentation, connection intervals, or hardware radio timing. Playback speed and timestamps (`u`) are discrete-event clock units.
2. **Application Pseudonyms != Link-Layer BLE RPAs:** Dynamic IDs (`B1`, `B3`) are domain-separated `HMAC-SHA256` tokens at the application/mesh layer. Physical BLE devices would still require synchronized link-layer Resolvable Private Address (RPA) rotation alongside application pseudonym rotation; hardware MAC tracking is outside the simulation model.
3. **Single-Timestamp Sibling Logging Caveat (`Δt = 0`):** In the single-epoch flooding engine used by Stage 1 sweeps and `TimingSweepPane`, a relaying node logs sibling forward events at a single simulated timestamp, yielding zero intra-node intervals (`Δt = 0`). Stage 4's `M = 6` multi-message workload model separates message intervals explicitly to test timing-tolerance `δ` sensitivity validly.
4. **TTL Candidate Evidence != Probability:** Fractional weight $\sum 1/|P(v)|$ measures how unambiguous the causal observations supporting $(u,v)$ were—it is **not** a Bayesian posterior probability of a physical radio link.
5. **Collision Count != Privacy Proof:** A collision group of size $k > 1$ in `Identity Lab -> Collisions` means $k$ identities shared identical signature features in that epoch. It does **not** constitute a formal $k$-anonymity proof against richer side channels or multi-epoch pooling.
6. **Passive Global Observer Assumptions:** The observer sees every broadcast packet in an epoch under a single consistent topology. Active attackers, Sybil injection, compromised nodes, and key extraction are outside the current threat model ([docs/threat-model.md](docs/threat-model.md)).

---

## 14. Troubleshooting and FAQ

### Setup & Runtime Issues

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| **`API: OFF` in top-right header** | FastAPI backend not running on `127.0.0.1:8000` | Start `uvicorn dconn_api.app:app --host 127.0.0.1 --port 8000` inside activated `.venv` |
| **`ModuleNotFoundError: No module named 'dconn'`** | Virtual environment not activated or editable install skipped | `source .venv/bin/activate && pip install -r requirements.txt && pip install -e .` |
| **`vite: command not found` or blank page** | `npm install` not run inside `frontend/` | `cd frontend && npm install && npm run dev -- --host 127.0.0.1 --port 5173` |
| **`Address already in use` (port `8000`, `5173`, or `8501`)** | Previous process still bound | Find with `lsof -i :8000` (or `:5173`/`:8501`) and stop the stale PID |
| **`Custom study job '...' not found` (`404`)** | Server restarted or old completed job evicted from bounded store | Polling automatically stops; dismiss notice and re-submit or select saved disk runs under `results/processed/custom_runs/` |

### Common UI Validation Messages (HTTP 422 Prevented Client-Side)
- **`Timing jitter cannot exceed transmission delay`**: Ensure `timing_jitter ≤ transmission_delay` (e.g., if `delay = 1.0`, `jitter ≤ 1.0`).
- **`Workload grid has X points (max 60 allowed by API)`**: In `Custom Studies`, keep `len(node_counts) × len(seeds) × len(timing_jitters) ≤ 60`.
- **`K Max Parents` input is greyed out / disabled**: `K Max Parents` only applies to `ambiguity_bounded`. `unique_candidate_only` enforces `K=1`; `all_candidates` enforces unbounded (`∞`).
- **`Node count must be an integer between 2 and 100`** (TTL Inference only): Synchronous TTL-causality inference caps `node_count` at `100` (`num_messages` at `12`) for responsive interactive execution, whereas Mesh Simulator / Identity Lab / Custom Studies allow `2–500`.

### Frequently Asked Questions (FAQ)
- **Q: Why does `Observer (Public)` hide Precision, Recall, F1, and true `node-X` IDs?**
  *A:* By design. A real passive observer has no oracle access to ground truth; DConn separates Observer API payloads on the server so students and evaluators can verify true attack capability without oracle cheating.
- **Q: Why does `B3` still leak edges in `TTL-Causality`?**
  *A:* Restricted disclosure (`B2`/`B3`) removes `neighbours[]` from announcements, and dynamic identities (`B1`/`B3`) rotate pseudonyms *between* epochs. Within an epoch, flooded packets still carry visible `TTL` counters, timestamps, and `message_id`s, allowing causal parent inference.
- **Q: Do interactive runs or Custom Studies overwrite the official research datasets?**
  *A:* **No.** Canonical Stage 1 & Stage 4 datasets under `results/` and `results/stage4/` are read-only for the API. Custom studies are written atomically into isolated directories under `results/processed/custom_runs/`.
- **Q: Can I view `Stage 6` Multi-Epoch TTL Pooling in the React UI?**
  *A:* Not currently. Stage 6A.2 (`stage6_multi_epoch_ttl_pooling`) exists as a verified library/experiment module in [src/dconn/experiments.py](src/dconn/experiments.py) and [experiments/run_stage6_multi_epoch_ttl_pooling.py](experiments/run_stage6_multi_epoch_ttl_pooling.py), without a dedicated UI tab or generated `results/stage6/` dataset.

---

## 15. Glossary of Terms

- **Application Pseudonym:** The observable sender string attached to messages and announcements within an epoch. Static in `B0`/`B2` (`stable-node-{id}`); rotated per epoch in `B1`/`B3`.
- **HMAC-SHA256:** Keyed cryptographic hash function used in DConn (`hmac.new`) to deterministically derive domain-separated 128-bit (`[:32]` hex) per-epoch pseudonyms from a node's simulation secret and epoch index.
- **Epoch:** A discrete protocol time window (`epoch = 0, 1, 2, ...`). Dynamic identities rotate across epoch boundaries while remaining fixed within a single epoch's flood.
- **TTL (Time-To-Live):** Integer hop counter decremented on each flood relay hop (`TTL = t -> t - 1`) to bound flooding range and prevent infinite loops.
- **Delay (`transmission_delay`):** Base per-hop propagation/forwarding delay in `SimPy` time units (`u`, default `1.0`).
- **Jitter (`timing_jitter`):** Maximum uniform timing perturbation added/subtracted around `transmission_delay`, bounded by `0 ≤ timing_jitter ≤ transmission_delay`.
- **Timing Tolerance ($\delta$ / `Tol δ`):** Maximum allowed timing difference used by the **Approximate Traffic Fingerprint** attack when matching timestamps/intervals across epochs.
- **Restricted Neighbour Disclosure:** Privacy defense enabled in `B2` and `B3` that removes explicit neighbour identity lists from periodic discovery announcements.
- **Minimum-Disclosure Token:** Opaque announcement payload (`announcement_id`, `protocol_version`, `identity`, `epoch`) broadcast in `B2`/`B3` in place of a neighbour list (`disclosure_mode = minimum_disclosure_token`).
- **Observer Perspective (`Observer (Public)`):** Server-scoped view containing *only* public transmissions, announcements, and observer-inferred candidates (`slot`-indexed, `extra="forbid"`).
- **Evaluator Perspective (`Evaluator Truth` / `Compare Overlay`):** Server-scoped ground-truth / benchmarking view exposing true node IDs, physical graph edges, `identity_to_node` maps, and attack `TP`/`FP`/`FN`/scores.
- **True Positive (TP):** Predicted identity link or graph edge that exists in ground truth.
- **False Positive (FP):** Predicted identity link or graph edge that does **not** exist in ground truth.
- **False Negative (FN):** Ground-truth identity link or graph edge that the attacker failed to infer.
- **Precision / Recall / F1 / Jaccard:** Complementary set-accuracy metrics: Precision = $\text{TP}/(\text{TP}+\text{FP})$, Recall = $\text{TP}/(\text{TP}+\text{FN})$, F1 = harmonic mean of Precision and Recall, Jaccard = $\text{TP}/(\text{TP}+\text{FP}+\text{FN})$.
- **First-Arrival Forwarding Tree (Target 1):** Directed-turned-undirected set of physical edges along which a flooded message first reached each node—the causal forwarding paths actually exercised during flooding.
- **Candidate Parent Set $P(v)$:** Set of prior transmissions of the same message at `TTL = child_ttl + 1` falling inside the causal delay window `[\tau_v - max_delay, \tau_v - min_delay]`.
- **Fractional Weight:** Ambiguity-weighted support score $\sum \frac{1}{|P(v)|}$ accumulated across supporting child observations; measures candidate sharpness rather than statistical edge probability.
- **Anonymity-Set / Collision Group:** Set of observed identities inside an epoch that produce identical observable traffic signatures, making them indistinguishable under that signature definition.
