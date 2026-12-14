# DConn — Enhancing Privacy in Decentralized Bluetooth Mesh Communication Using Dynamic Identities

**Research scope:** An abstract discrete-event simulation of a BLE-inspired decentralized mesh flooding protocol.

---

## 1. Abstract

Decentralized mesh flooding protocols allow peer devices to relay messages across multiple hops without central coordination, but naive designs expose persistent application identifiers and explicit 1-hop neighbour lists in cleartext metadata. Within an abstract discrete-event simulation model built on Python (`SimPy` and `NetworkX`), DConn evaluates two protocol-level privacy mechanisms: **epoch-based dynamic application identities** derived via domain-separated HMAC-SHA256 pseudonyms, and **restricted neighbour disclosure** using minimum-disclosure announcement tokens that omit neighbour lists. Across controlled canonical privacy experiments (`B0–B3`) spanning 10, 50, and 100 nodes over 5 seeds, dynamic application identities reduce direct same-identifier linkability F1 from `1.0000` (`B0`, `B2`) to `0.0000` (`B1`, `B3`), and restricted neighbour disclosure reduces explicit announcement-based graph reconstruction F1 from `1.0000` (`B0`, `B1`) to `0.0000` (`B2`, `B3`). At the same time, passive traffic-fingerprint correlation based on burst counts, TTL sequences, and timestamps remains possible across all four scenarios (`exact_traffic` F1 = `0.6532` at 10 nodes, `0.2986` at 50 nodes, and `0.2347` at 100 nodes under zero jitter), demonstrating that pseudonym rotation and restricted neighbour announcements alone do not confer complete anonymity against behavioural traffic analysis.

---

## 2. Research Problem

In DConn's abstract discrete-event mesh flooding model, nodes emit presence announcements and generate per-neighbour forwarding events across graph links (physical BLE radio broadcasting is not modeled). When application-layer sender identifiers remain static across epochs and announcements publish 1-hop neighbour lists, a passive global observer can:

1. **Track devices across time** via direct visible-identity matching or behavioural transmission fingerprints (`direct`, `exact_traffic`, `approximate_traffic` attacks).
2. **Reconstruct the network topology** directly from disclosed announcement neighbour lists (`announcement_only` graph inference).

Detailed problem framing and assumptions are documented in [docs/research-problem.md](docs/research-problem.md).

---

## 3. Research Objectives

**Main Research Objective:** To design, simulate, and empirically evaluate an epoch-based dynamic application identity and restricted neighbour disclosure scheme within a reproducible discrete-event mesh workbench under strict passive-observer separation.

**Specific Objectives:**
1. Implement deterministic per-epoch HMAC-SHA256 pseudonym derivation ([src/dconn/identity.py](src/dconn/identity.py)) and domain-separated minimum-disclosure announcement tokens ([src/dconn/neighbour_policy.py](src/dconn/neighbour_policy.py)).
2. Construct a discrete-event multi-message flooding simulator ([src/dconn/flooding.py](src/dconn/flooding.py), [src/dconn/simulation.py](src/dconn/simulation.py)) featuring shared `SimPy` clock scheduling, TTL-limited forwarding, duplicate suppression, and evaluator-only first-arrival provenance (`first_arrival_parent`, `first_arrival_tree_edges`, and chronological `journey_events`).
3. Evaluate passive-observer attacks (`direct`, `exact_traffic`, `approximate_traffic`, message-aware workload correlation, `announcement_only` graph reconstruction, and `ttl_causality` inference) in [src/dconn/correlation.py](src/dconn/correlation.py) and [src/dconn/observer.py](src/dconn/observer.py) across canonical multi-seed studies (`B0–B3`, mesh sizes `10, 50, 100`, seeds `11, 22, 33, 44, 55`, and timing jitter `0.0, 0.2`).
4. Provide an interactive six-workspace research workbench (`FastAPI` + `React` + `Streamlit` fallback) supporting `Mesh Simulator`, `Custom Topology`, `Experiments`, `Identity Lab`, `Graph Forensics`, `Timing & Data`, and `Message Journey & Event Timeline` with strict server-side Observer/Evaluator separation.

---

## 4. Main Privacy Mechanisms

| Mechanism | Source Implementation | Behaviour |
| :--- | :--- | :--- |
| **Dynamic application identity** | `generate_dynamic_identity` in [src/dconn/identity.py](src/dconn/identity.py) and `generate_simulation_secrets` in [src/dconn/simulation.py](src/dconn/simulation.py) | Each simulated node receives its own deterministic 256-bit secret (`node_secrets[node]`) for pseudonym generation (`shared_secret` argument), deriving a 16-byte (32-hex-char) pseudonym per 64-bit unsigned `epoch` via `HMAC-SHA256(node_secret, b"DConn/application-identity/v1" + epoch_bytes)[:16]`. Key exchange, distribution, synchronization, and re-keying are not implemented. |
| **Restricted neighbour disclosure** | `generate_announcement_id` and `create_announcement` in [src/dconn/neighbour_policy.py](src/dconn/neighbour_policy.py); `simulate_privacy_scenario` in [src/dconn/simulation.py](src/dconn/simulation.py); `ObserverAnnouncement` in [src/dconn_api/schemas.py](src/dconn_api/schemas.py) | `create_announcement()` derives a domain-separated `announcement_id` (`b"DConn/announcement-identity/v1"`) and returns `{"announcement_id", "epoch", "protocol_version": 1}`. The simulator and API serialize restricted Observer announcements as `{"identity": announcement_id, "epoch", "protocol_version": 1, "announcement_id"}` with `neighbours` omitted. |
| **Multi-message flooding & provenance** | `MultiMessageFloodResult`, `MessageScheduleItem`, `simulate_flooding` in [src/dconn/flooding.py](src/dconn/flooding.py) | Executes single- and multi-message floods on a shared `SimPy` simulation clock with configurable `TTL`, duplicate-message suppression (`DROP`), per-node `first_arrival_parent` forwarding trees, and destination delivery tracking (`journey_events`). |

### Passive Observer Attack Suite

Implemented in [src/dconn/correlation.py](src/dconn/correlation.py) and [src/dconn/observer.py](src/dconn/observer.py):

- **Direct identity matching (`correlate_direct_identities`):** Links identical visible sender identifiers across epochs (`1.0000` F1 under static identities `B0`/`B2`, `0.0000` under per-epoch HMAC rotation `B1`/`B3`).
- **Exact traffic correlation (`correlate_epochs`):** Matches per-epoch transmission bursts using `(tx_count, ttl_sequence, timestamps, intervals)`.
- **Approximate traffic correlation (`correlate_epochs_approximate`):** Matches signatures using `(tx_count, ttl_sequence)` and inter-transmission intervals within configurable tolerance `timing_tolerance` (`δ`).
- **Message-aware traffic correlation (`correlate_workload_epochs_exact`, `correlate_workload_epochs_approximate`):** Segments multi-message epochs by `message_id` (`extract_message_grouped_signatures`) to evaluate identity correlation across varying-source workloads (Stage 4 datasets under `results/stage4/`).
- **Announcement-only graph reconstruction:** Parses explicit `neighbours[]` lists exposed in `B0`/`B1` announcements (`1.0000` F1 under ordinary disclosure; `0.0000` when omitted in `B2`/`B3`).
- **TTL-causality inference (`infer_edges_ttl_causality`):** Infers directional parent candidate sets `P(v)` from `(sender_visible, message_id, ttl, time)` observations within the delay window across three modes (`unique_candidate_only`, `ambiguity_bounded`, `all_candidates`). **Important:** TTL inference yields **candidate causal links** (and fractional edge support weights, not physical edge probabilities) rather than confirmed physical edges, and separates evaluation against Target 1 (`first_arrival_forwarding_edges`) and Target 2 (`physical_graph_edges`). In addition, `pool_ttl_causality_across_epochs` (Phase 6A.2 pilot) supports multi-epoch TTL candidate accumulation in [experiments/run_stage6_multi_epoch_ttl_pooling.py](experiments/run_stage6_multi_epoch_ttl_pooling.py).

---

## 5. `B0–B3` Scenario Overview

Defined in `SCENARIOS` inside [src/dconn/experiments.py](src/dconn/experiments.py):

| Scenario | Application Identity | Neighbour Disclosure | Evaluated Purpose |
| :--- | :--- | :--- | :--- |
| **B0** | Static (`stable-node-{i}`) | Ordinary (`neighbours` list included) | Unprotected baseline |
| **B1** | Dynamic (HMAC-SHA256 per epoch) | Ordinary (`neighbours` list included) | Isolates effect of dynamic application identity |
| **B2** | Static (`stable-node-{i}`) | Restricted (minimum-disclosure token) | Isolates effect of restricted neighbour disclosure |
| **B3** | Dynamic (HMAC-SHA256 per epoch) | Restricted (minimum-disclosure token) | Combined application-level privacy configuration |

---

## 6. System Architecture

```text
  src/dconn/ (Pure Python Research Engine: SimPy + NetworkX)
       │
       ├──► experiments/ ──► results/*.csv & results/figures/*.png (Canonical Study Outputs)
       │
       ├──► src/dconn_api/ (FastAPI + Pydantic v2 + Server-Side Observer Sanitizer)
       │          │
       │          └──► frontend/ (React 19 + TypeScript + Three.js / R3F + Vite)
       │
       └──► dashboard/ (Preserved Streamlit Engineering Workbench Fallback)
```

- **Research Engine (`src/dconn/`):** Core topology generation, `SimPy` flooding, cryptographic pseudonym derivation, passive observer capture, correlation attacks, graph reconstruction metrics, and reproducible multi-epoch suites.
- **API & Security Boundary (`src/dconn_api/`):** REST lifecycle (`POST` to create cached runs, `GET` with `?perspective=observer|evaluator_truth|evaluator_overlay`) with `ConfigDict(extra="forbid")` Pydantic models ensuring observer responses never contain `receiver`, `ground_truth_edges`, `identity_to_node`, or evaluator metrics.
- **Interactive Workbench (`frontend/`) & Streamlit Fallback (`dashboard/`):** Multi-workspace research GUI consuming `dconn_api` over port `8000` (Vite dev proxy on port `5173`), alongside the standalone Streamlit interface on port `8501`.

---

## 7. Technology Stack

- **Simulation & Analytics (`requirements.txt`, `pyproject.toml`):** Python `>= 3.11` (verified on Python `3.13.9`), `networkx==3.7`, `simpy==4.1.2`, `numpy==2.5.5`, `pandas==3.1.2`, `matplotlib==3.11.2`.
- **Backend API & Testing:** `fastapi==0.165.1`, `uvicorn==0.55.0`, `pydantic==2.14.4`, `httpx2==2.17.2`, `pytest==9.2.0`.
- **Primary Web Workbench (`frontend/package.json`):** React `^19.0.0`, TypeScript `^5.7.2`, Vite `^6.1.0`, Three.js `^0.174.0` (`@react-three/fiber`, `@react-three/drei`), TanStack Query `^5.0.0`, Zustand `^5.0.0`, `react-resizable-panels`.
- **Fallback Dashboard:** `streamlit==1.68.0`.

---

## 8. Main Application Workspaces

DConn's primary React/TypeScript workbench (`frontend/`) preserves a neutral Qt/Qtenv-inspired light workstation theme across six workspaces, backed by three server-scoped views (`Observer (Public)`, `Evaluator Truth`, `Compare Overlay`):

1. **Mesh Simulator:** Interactive `2D Planar`, `2.5D Iso`, and `3D Orbit` network topology viewport (with automatic 2D SVG Canvas fallback if WebGL is unavailable), Object Navigator, Contextual Inspector, playback scrubber (`Run`, `Pause`, `Step`, `Reset`), and synchronized `Message Journey Timeline`.
2. **Custom Topology:** Interactive SVG graph editor for placing/dragging nodes, connecting and deleting links (blocking self-loops and duplicate edges), saving and reloading topologies (`/api/v1/custom-topologies`), running `B0–B3` message simulations on user-defined graphs (`/api/v1/custom-topologies/simulations`), and launching downstream analyses across Experiments, Identity Lab, Graph Forensics, and Timing & Data.
3. **Experiments:** Multi-scenario `B0–B3` comparison matrix (standard or custom-topology `B0–B3` runs), canonical parameter sweeps, Stage 4 Benchmarks (rendering live dynamic CSV-backed comparison and scaling charts computed from `workload_correlation_summary.csv` and `ttl_inference_summary.csv`, without the legacy static PNG figure gallery), and isolated background custom studies (`results/processed/custom_runs/`).
4. **Identity Lab:** Multi-epoch identity swimlane timeline comparing `Direct Same-ID`, `Exact Traffic Fingerprint`, and `Approx. Traffic Fingerprint` matching, matched static-vs-dynamic comparisons (`B0` vs `B1`, `B2` vs `B3`), collision-group diagnostics, and perspective-isolated CSV/JSON export.
5. **Graph Forensics:** Interactive reconstruction canvases supporting both **Announcement-Only (Stage 1)** and **TTL-Causality (Stage 3)** (`unique_candidate_only`, `ambiguity_bounded`, `all_candidates`), separate Target 1 (`first_arrival_forwarding_edges`) vs. Target 2 (`physical_graph_edges`) evaluation matrices, observation evidence navigation, and custom-topology run inspection.
6. **Timing & Data:** Transmission timestamp and inter-TX interval distributions, `SimPy` timing-tolerance sweeps, single-run telemetry, and a paginated read-only Data Explorer over canonical Stage 1–4 CSV datasets with unrounded exports.

### Message Journey, Event Timeline & Journey Focus

Both **Mesh Simulator** and **Custom Topology** support end-to-end message propagation configuration and inspection:

- **Message Configuration:** Select a flooding **Source (`Src`)**, optional **Intended Destination (`Dst`)** (`None (Broadcast)` or any valid node ID), optional **Message ID (`Msg ID`)**, and optional Evaluator-only **Payload label**.
- **Chronological Event Timeline:** Records ordered discrete-event simulation steps: `TX` (transmission), `RX` (reception), `FWD` (forwarding), `DROP` (duplicate-message suppression), and `DEL` (destination delivery), with type/TTL/status filtering and click-to-seek synchronization.
- **Journey Focus Visualization Modes:**
  - `Destination Path` *(default)*: Highlights the actual Evaluator first-arrival forwarding chain (`Src -> ... -> Dst`), hop count, and delivery time while fading off-path nodes and edges (or reporting unreachable status).
  - `Full Flooding`: Shows complete flooding propagation, first-arrival forwarding tree branches, and `DROP` suppression rings.
  - `Step-by-Step`: Steps chronologically through tied-timestamp and causal events across the viewport and timeline.
- **Observer / Evaluator Separation:** Server-side sanitization ([src/dconn_api/sanitizer.py](src/dconn_api/sanitizer.py)) strips receiver IDs, `first_arrival_parent`, `first_arrival_tree_edges`, `journey_events`, payload labels, and ground-truth edges before `Observer (Public)` responses leave FastAPI, allowing only observer-visible transmissions (`TX` broadcast pulse) and announcements.

---

## 9. Project Directory Structure

```text
DConn/
├── dashboard/              # Preserved Streamlit multi-page workbench (fallback UI)
├── docs/                   # Formal Phase 2 research documentation
├── experiments/            # Canonical study scripts and figure generators
├── frontend/               # React 19 + TypeScript + Three.js workbench
├── results/
│   ├── *.csv               # Canonical Stage 1 correlation and graph reconstruction CSVs
│   ├── figures/            # Generated Stage 1 300 DPI matplotlib PNG charts
│   ├── provenance/         # Retrospective provenance manifests (schema dconn.provenance/v1)
│   ├── processed/          # Isolated custom_runs/ and custom_topologies/ outputs
│   └── stage4/             # Canonical Stage 4 workload & TTL inference CSVs and PNG artifacts
├── src/
│   ├── dconn/              # Core simulation engine, privacy controls, attacks, metrics
│   └── dconn_api/          # FastAPI server, Pydantic schemas, observer sanitizer
├── tests/                  # Pytest unit, API contract, parity, custom topology, and security tests
├── USER_GUIDE.md           # Step-by-step workbench user manual
├── pyproject.toml          # Package metadata and pytest configuration
└── requirements.txt        # Pinned Python dependencies
```

---

## 10. Installation and Execution Instructions

> **Local Development Notice:** These instructions are for **local development** only, not public or production deployment. No database, message broker, or external API key is required for the documented local startup.

### Fresh-Clone Setup Checklist (macOS / Linux)

#### 1. Prerequisites
- **Python `3.11` or newer** (`python3 --version`)
- **Node.js `18` or newer and `npm`** (`node --version`, `npm --version`)
- **Git** (`git --version`)

#### 2. Clone and Install Backend Dependencies
```bash
git clone https://github.com/sanker1234/DConn.git
cd DConn

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
```

#### 3. Frontend Installation
From the `DConn` repository root:
```bash
cd frontend
npm install
```

#### 4. Complete Application Startup (Two Terminals)
Keep both processes running concurrently during local development (`frontend/vite.config.ts` proxies `/api` requests from port `5173` to `127.0.0.1:8000`):

**Terminal 1 — FastAPI Backend (`8000`):**
```bash
cd DConn
source .venv/bin/activate
uvicorn dconn_api.app:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — React + Vite Workbench (`5173`):**
```bash
cd DConn/frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

#### 5. Browser URLs
- **Workbench:** `http://127.0.0.1:5173`
- **FastAPI documentation:** `http://127.0.0.1:8000/docs`

### Run Streamlit Fallback Dashboard (Port `8501`)
The legacy Streamlit dashboard remains available as a fallback UI (`http://127.0.0.1:8501`) and does not require the Node frontend:
```bash
cd DConn
source .venv/bin/activate
streamlit run dashboard/app.py --server.port 8501 --server.address 127.0.0.1
```

### Run Canonical Experiments (Read-Only Reproduction)
```bash
python experiments/run_correlation_study.py
python experiments/run_graph_reconstruction_study.py
python experiments/generate_visualizations.py
```

### Common Troubleshooting

- **Python not found (`python3: command not found` / `python: command not found`):** Install Python `3.11+` (`python3 --version`), then create and activate `.venv` (`source .venv/bin/activate`) before invoking `python`, `pip`, or `uvicorn`.
- **npm not found (`npm: command not found`):** Install Node.js `18+` (which includes `npm`) and restart your shell so `PATH` picks up `node` and `npm`.
- **Backend unavailable (Workbench shows API/network errors or `ECONNREFUSED 127.0.0.1:8000`):** Confirm Terminal 1 is running `uvicorn dconn_api.app:app --host 127.0.0.1 --port 8000` without errors and verify `http://127.0.0.1:8000/docs` loads in your browser.
- **Port already in use (`Address already in use` on `8000`, `5173`, or `8501`):** Check what is bound to the port (`lsof -i :8000` / `:5173` / `:8501`) and stop the stale process, or pick another port (note: changing the backend port requires updating the `/api` proxy target in `frontend/vite.config.ts`).
- **Python dependency or import errors (`ModuleNotFoundError: No module named 'dconn'` or missing package):** Confirm `.venv` is activated (`which python` points inside `.venv`), re-run `pip install -r requirements.txt && pip install -e .`, and launch commands from the `DConn` repository root.
- **Frontend dependency errors (`vite: command not found`, missing packages, or native module errors):** Confirm `node --version` is `18+`, run `npm` commands inside `DConn/frontend`, and if `node_modules` is incomplete run `npm ci` or remove `frontend/node_modules` and re-run `npm install`.

---

## 11. Testing Instructions

```bash
# Full Python test suite (simulation engine, metrics, API contracts, parity, observer isolation)
.venv/bin/pytest -q

# Verify research provenance manifests against canonical CSV/PNG checksums
.venv/bin/python -m dconn_api.services.provenance --check

# Frontend TypeScript check, Node unit tests, and Vite production bundle
./frontend/node_modules/.bin/tsc -p frontend/tsconfig.json --noEmit
node --test frontend/tests/*.test.*
cd frontend && npm run build
```

---

## 12. Phase Roadmap Status

| Phase | Status | Scope Summary |
| :--- | :--- | :--- |
| **Phases 1–5** | **Complete** | Discrete-event flooding & `B0–B3` baselines, Stage 1–4 canonical studies, provenance manifests (`results/provenance/`), React/FastAPI workbench (6 workspaces), Message Journey & Journey Focus, Custom Topology, and security/API hardening. |
| **Phase 6A** | **Implemented; pilot evaluation ongoing** | Multi-epoch TTL-causality topology pooling (`pool_ttl_causality_across_epochs`, `run_multi_epoch_ttl_pooling_study`, [experiments/run_stage6_multi_epoch_ttl_pooling.py](experiments/run_stage6_multi_epoch_ttl_pooling.py)). |
| **Phase 6B** | **Specification approved; implementation pending** | Software-simulated private peer & neighbour discovery design (`docs`/design specification reviewed; code not yet implemented). |
| **Phase 6C** | **Planned, not approved** | Future mutual authentication / session continuity extensions. |
| **Phase 7** | **Pending** | Subsequent evaluation and documentation stages. |

---

## 13. Research Scope and Limitations

DConn is a **software-only BLE-inspired discrete-event simulation** implemented with Python, `SimPy`, and `NetworkX`; it is **not** a physical Bluetooth Low Energy RF testbed and includes no physical Bluetooth hardware, radio propagation, RSSI measurement, or hardware validation. Key boundaries include:
- Dynamic application identities use domain-separated HMAC-SHA256 pseudonyms at the simulation application layer and defeat only direct visible-ID string matching; passive traffic-fingerprint correlation (timing, burst counts, TTL patterns, message workloads) remains effective across `B0–B3`.
- Application pseudonyms are not BLE link-layer MAC or Resolvable Private Address (RPA) rotation, which are not modeled in the simulator and remain external requirements for real deployments. Physical RF channels, collisions, MTU segmentation, and radio contention are outside the simulation scope.
- TTL-causality inference (`infer_edges_ttl_causality`) yields **candidate causal links** (often ambiguous across multiple candidate parents), not confirmed physical graph edges; fractional weights denote inverse candidate-set sizing (`1 / |P|`), not calibrated physical adjacency probabilities.
- Strict Observer/Evaluator separation is enforced: passive Observer views cannot access Evaluator-only ground truth (`receiver`, `first_arrival_parent`, `identity_to_node`, `ground_truth_edges`, payload labels, or TP/FP/FN metrics).
- Single-timestamp logging of sibling transmissions causes zero intra-node intervals in canonical epoch runs without per-message grouping, making legacy `approximate_traffic` insensitive to timing jitter and tolerance sweeps.
- A formal literature review and verified academic bibliography remain required prior to formal thesis/paper submission.

See [docs/limitations.md](docs/limitations.md) and [docs/results-interpretation.md](docs/results-interpretation.md) for the complete technical analysis.

---

## 14. Detailed Research Documents

- [Complete User Guide](USER_GUIDE.md) — Step-by-step workbench manual covering all workspaces, scenarios `B0–B3`, controls, metrics, practical experiments, and troubleshooting.
- [Research Problem, Objectives & Assumptions](docs/research-problem.md)
- [Threat Model & Security Boundaries](docs/threat-model.md)
- [Experimental Methodology & Metrics](docs/methodology.md)
- [Known Limitations & Future Work](docs/limitations.md)
- [Results Interpretation & Claim-vs-Evidence Audit](docs/results-interpretation.md)
