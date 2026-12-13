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
1. Implement deterministic per-epoch HMAC-SHA256 pseudonym derivation (`src/dconn/identity.py`) and domain-separated minimum-disclosure announcement tokens (`src/dconn/neighbour_policy.py`).
2. Construct a discrete-event multi-hop flooding and passive-observation simulator (`src/dconn/flooding.py`, `src/dconn/observer.py`, `src/dconn/simulation.py`) enforcing separation between observer-visible captures and evaluator ground truth.
3. Quantify direct identity linkability, traffic-fingerprint correlation (`exact_traffic`, `approximate_traffic`), and announcement-based graph reconstruction in canonical multi-seed studies across `B0–B3`, mesh sizes (`10, 50, 100`), seeds (`11, 22, 33, 44, 55`), and timing jitter (`0.0, 0.2`), alongside supplementary single-run engine measurements of simulated flooding delivery and latency.
4. Provide an interactive research workbench (`FastAPI` + `React` + `Streamlit` fallback) with verified server-side observer scoping for inspecting topology reconstruction, cross-epoch identity transitions, and timing telemetry.

---

## 4. Main Privacy Mechanisms

| Mechanism | Source Implementation | Behaviour |
| :--- | :--- | :--- |
| **Dynamic application identity** | `generate_dynamic_identity` in [src/dconn/identity.py](src/dconn/identity.py) and `generate_simulation_secrets` in [src/dconn/simulation.py](src/dconn/simulation.py) | Each simulated node receives its own deterministic 256-bit secret (`node_secrets[node]`) for pseudonym generation (`shared_secret` argument), deriving a 16-byte (32-hex-char) pseudonym per 64-bit unsigned `epoch` via `HMAC-SHA256(node_secret, b"DConn/application-identity/v1" + epoch_bytes)[:16]`. Key exchange, distribution, synchronization, and re-keying are not implemented. |
| **Restricted neighbour disclosure** | `generate_announcement_id` and `create_announcement` in [src/dconn/neighbour_policy.py](src/dconn/neighbour_policy.py); `simulate_privacy_scenario` in [src/dconn/simulation.py](src/dconn/simulation.py); `ObserverAnnouncement` in [src/dconn_api/schemas.py](src/dconn_api/schemas.py) | `create_announcement()` derives a domain-separated `announcement_id` (`b"DConn/announcement-identity/v1"`) and returns `{"announcement_id", "epoch", "protocol_version": 1}`. The simulator and API serialize restricted Observer announcements as `{"identity": announcement_id, "epoch", "protocol_version": 1, "announcement_id"}` with `neighbours` omitted. |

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

1. **Mesh Simulator:** Interactive 2D Planar, 2.5D Isometric, and 3D Orbit network topology simulator with packet-transmission playback, node/edge inspection, and synchronized Event Console.
2. **Experiments:** Multi-scenario `B0–B3` matrix comparing communication performance vs. privacy leakage, canonical parameter sweeps, and isolated custom studies (`results/processed/custom_runs/`).
3. **Identity Lab:** Cross-epoch identity swimlane timeline comparing `direct`, `exact_traffic`, and `approximate_traffic` matching with deterministic traffic-signature inspection.
4. **Graph Forensics:** Interactive link-analysis canvas classifying `TP`, `FP`, and `FN` edges in Evaluator mode and inspecting backend `neighbours[]` announcement evidence.
5. **Timing & Data:** Transmission timestamp and inter-TX interval distributions, `SimPy` timing-tolerance sweeps, and searchable read-only canonical CSV exploration with unrounded CSV/JSON export.

---

## 9. Project Directory Structure

```text
DConn/
├── dashboard/              # Preserved Streamlit multi-page workbench (fallback UI)
├── docs/                   # Formal Phase 2 research documentation
├── experiments/            # Canonical study scripts and figure generators
├── frontend/               # React 19 + TypeScript + Three.js workbench
├── results/
│   ├── *.csv               # Canonical correlation and graph reconstruction CSVs
│   ├── figures/            # Generated 300 DPI matplotlib PNG charts
│   └── processed/          # Isolated custom_runs/ output directory
├── src/
│   ├── dconn/              # Core simulation engine, privacy controls, attacks, metrics
│   └── dconn_api/          # FastAPI server, Pydantic schemas, observer sanitizer
├── tests/                  # Pytest unit, API contract, parity, and observer security tests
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

# Frontend TypeScript check and Vite production bundle
cd frontend && npm run build
```

---

## 12. Research Scope and Limitations

DConn is a **BLE-inspired discrete-event simulation** implemented with `SimPy` and `NetworkX`; it is **not** a physical Bluetooth Low Energy RF or hardware link-layer testbed. Key boundaries include:
- Dynamic application identities defeat only direct visible-ID string matching; traffic-fingerprint correlation remains effective across `B0–B3`.
- Physical BLE link-layer MAC / Resolvable Private Addresses (RPAs) are not represented in the simulator, and synchronized RPA rotation is not implemented or tested; link-layer address privacy is an external requirement for any future physical deployment. Physical RF channels, collisions, MTU segmentation, and radio contention are also outside the simulation scope.
- Single-timestamp logging of sibling transmissions causes zero intra-node intervals in the current flooding engine, making `approximate_traffic` insensitive to timing jitter and tolerance sweeps.
- A formal literature review and verified academic bibliography have not yet been compiled in this repository and remain required prior to final thesis/paper submission.

See [docs/limitations.md](docs/limitations.md) and [docs/results-interpretation.md](docs/results-interpretation.md) for the complete technical analysis.

---

## 13. Detailed Research Documents

- [Complete User Guide](USER_GUIDE.md) — Step-by-step workbench manual covering all workspaces, scenarios `B0–B3`, controls, metrics, practical experiments, and troubleshooting.
- [Research Problem, Objectives & Assumptions](docs/research-problem.md)
- [Threat Model & Security Boundaries](docs/threat-model.md)
- [Experimental Methodology & Metrics](docs/methodology.md)
- [Known Limitations & Future Work](docs/limitations.md)
- [Results Interpretation & Claim-vs-Evidence Audit](docs/results-interpretation.md)
