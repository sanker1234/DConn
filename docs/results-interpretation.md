# Results Interpretation and Research Validation Audit

**Canonical Sources:** [results/correlation_study_summary.csv](../results/correlation_study_summary.csv), [results/correlation_study_transitions.csv](../results/correlation_study_transitions.csv), [results/graph_reconstruction_study_summary.csv](../results/graph_reconstruction_study_summary.csv), [results/graph_reconstruction_study_runs.csv](../results/graph_reconstruction_study_runs.csv)

> **Literature & Citation Note:** No external papers or benchmarks are cited here because no verified bibliography exists in the repository yet. All metrics below are verified directly against canonical CSVs and `src/dconn/`.

---

## 1. Observed Experimental Results (`results/*.csv`)

### A. Direct Identity Correlation (`attack = direct`)
From `results/correlation_study_summary.csv` (identical across `timing_jitter ∈ {0.0, 0.2}` and `N ∈ {10, 50, 100}` over 5 seeds):
- **`B0` and `B2` (Static Identity):** `precision_mean = 1.0000`, `recall_mean = 1.0000`, `f1_mean = 1.0000` (`f1_std = 0.0000`).
- **`B1` and `B3` (Dynamic HMAC Identity):** `precision_mean = 0.0000`, `recall_mean = 0.0000`, `f1_mean = 0.0000` (`f1_std = 0.0000`).

### B. Announcement-Only Graph Reconstruction (`attack = announcement_only`)
From `results/graph_reconstruction_study_summary.csv` (`epoch = 1`, `N ∈ {10, 50, 100}`, 5 seeds):
- **`B0` and `B1` (Ordinary Disclosure):** `precision_mean = 1.0000`, `recall_mean = 1.0000`, `f1_mean = 1.0000`, `jaccard_mean = 1.0000` (`std = 0.0000`).
- **`B2` and `B3` (Restricted Disclosure):** `precision_mean = 0.0000`, `recall_mean = 0.0000`, `f1_mean = 0.0000`, `jaccard_mean = 0.0000` (`std = 0.0000`).

### C. Traffic-Fingerprint Correlation (`exact_traffic` and `approximate_traffic`)
From `results/correlation_study_summary.csv` and `results/correlation_study_transitions.csv` (values are **identical across all four scenarios `B0–B3`**, `max pairwise F1 diff = 0.0`):

| Attack | Timing Jitter | `N = 10` (`P / R / F1 ± std`) | `N = 50` (`P / R / F1 ± std`) | `N = 100` (`P / R / F1 ± std`) |
| :--- | :--- | :--- | :--- | :--- |
| **Exact Traffic** | `0.0` | `1.0000 / 0.4978 / 0.6532 ± 0.1396` | `1.0000 / 0.1760 / 0.2986 ± 0.0380` | `1.0000 / 0.1340 / 0.2347 ± 0.0593` |
| **Exact Traffic** | `0.2` | `1.0000 / 0.1044 / 0.1891 ± 0.0100` | `1.0000 / 0.0200 / 0.0392 ± 0.0000` | `1.0000 / 0.0100 / 0.0198 ± 0.0000` |
| **Approx. Traffic** (`δ=0.45`) | `0.0` | `1.0000 / 0.4978 / 0.6532 ± 0.1396` | `1.0000 / 0.1760 / 0.2986 ± 0.0380` | `1.0000 / 0.1340 / 0.2347 ± 0.0593` |
| **Approx. Traffic** (`δ=0.45`) | `0.2` | `1.0000 / 0.4978 / 0.6532 ± 0.1396` | `1.0000 / 0.1760 / 0.2986 ± 0.0380` | `1.0000 / 0.1340 / 0.2347 ± 0.0593` |

### D. Supplementary Live-Engine Communication Performance (`src/dconn/experiments.py`, `src/dconn/metrics.py`)
**Scope Distinction:** Canonical `results/*.csv` datasets (`correlation_study_*.csv` and `graph_reconstruction_study_*.csv`) do **not** persist communication-performance measurements (`delivery_ratio`, latency, `duplicate_drops`, or `transmissions`). The values below are **supplementary single-seed (`seed = 11`) live engine measurements** (`epoch = 1`, `ttl = 10`, `transmission_delay = 1.0`, `timing_jitter = 0.0`) across `B0–B3`, distinct from the multi-seed canonical privacy results above:
- `N = 10`: `delivery_ratio = 1.0000`, `mean_latency = 1.5556`, `p95_latency = 2.0000`, `transmissions = 19`, `duplicate_drops = 10`, `estimated_bytes = None`.
- `N = 50`: `delivery_ratio = 1.0000`, `mean_latency = 2.0000`, `p95_latency = 3.0000`, `transmissions = 371`, `duplicate_drops = 322`, `estimated_bytes = None`.
- `N = 100`: `delivery_ratio = 1.0000`, `mean_latency = 1.9596`, `p95_latency = 3.0000`, `transmissions = 1577`, `duplicate_drops = 1478`, `estimated_bytes = None`.

---

## 2. Interpretation, Assumptions, and Unsupported Claims

### Interpretation
1. **Direct Identity Correlation:** Dynamic HMAC application identities (`B1`, `B3`) defeat the implemented direct string-matching attack (`F1 = 1.0000 -> 0.0000`), subject to per-node deterministic secret separation (`node_secrets[node]`), synchronized `epoch` counters, and external link-layer address privacy requirements.
2. **Announcement-Only Graph Reconstruction:** Restricted neighbour disclosure (`B2`, `B3`) prevents the implemented explicit neighbour-list reconstruction attack (`F1 = 1.0000 -> 0.0000`). It does **not** establish protection against traffic-based or TTL-causality graph inference.
3. **Exact Traffic Correlation:** Traffic-fingerprint correlation remains possible across all four configurations (`B0–B3` produce identical scores). Larger network sizes reduce measured `exact_traffic` F1 (`0.6532 -> 0.2986 -> 0.2347` at `jitter = 0.0`) because more nodes collide onto identical `(tx_count, ttl_sequence, timestamps)` tuples, causing uniqueness-gated correlation to abstain (high `precision = 1.0000`, lower `recall`).
4. **Approximate Traffic Correlation (`jitter = 0.0` vs. `0.2`):** Because `dconn.flooding` records all sibling transmissions of a forwarding node at a single `env.now` timestamp, every intra-node inter-transmission interval is `0.0`. Dropping absolute start times in `correlate_epochs_approximate` therefore cancels out per-hop timestamp shifts under `timing_jitter = 0.2` and yields `F1` values identical to zero jitter (`0.6532 / 0.2986 / 0.2347`). Consequently, **current `approximate_traffic` and `timing_tolerance` sweep results cannot be used as evidence of timing robustness**.
5. **Communication Performance:** Identical `delivery_ratio`, latency, and `transmissions` across `B0–B3` in supplementary live-engine runs reflect the simulator abstraction, in which abstract mesh flooding runs identically on the same graph while presence announcements are modeled outside the flood channel and `estimated_bytes` is `None`. Because canonical `results/*.csv` files omit these measurements, current canonical studies do not establish statistically validated multi-seed performance preservation.

### Explicit Assumptions
- Each simulated node receives its own deterministic secret via `generate_simulation_secrets()` strictly for pseudonym/token generation; key exchange, distribution, synchronization, and re-keying are not implemented or evaluated.
- Physical BLE MAC/RPA addresses are not represented in the simulator (synchronized RPA rotation is neither implemented nor tested); link-layer address privacy is an external requirement for physical deployment.
- Identical static topologies and `source = 0` single-message floods occur in every epoch.

### Unsupported Claims (Must Not Be Made)
- Do **not** claim `B1` or `B3` guarantees complete anonymity or defends against all passive tracking attacks.
- Do **not** claim `B2` or `B3` prevents all forms of topology reconstruction (only explicit neighbour-list reconstruction is tested).
- Do **not** cite `timing_tolerance` sweeps or `approximate_traffic` results as evidence that timing defenses fail or succeed in realistic multi-burst traffic.
- Do **not** present `SimPy` timing, supplementary single-seed flooding parity, or unpersisted metrics as physical Bluetooth Low Energy radio measurements, multi-seed canonical performance validation, or proof of zero communication/bandwidth overhead.

---

## 3. Claim-versus-Evidence Summary Table

| Research Claim | Empirical Evidence | Classification | Source |
| :--- | :--- | :--- | :--- |
| Dynamic application identities prevent direct cross-epoch ID matching. | `direct` F1 drops from `1.0000` (`B0, B2`) to `0.0000` (`B1, B3`). | **Supported** (under simulation assumptions). | [correlation_study_summary.csv](../results/correlation_study_summary.csv) |
| Restricted disclosure blocks explicit neighbour-list graph reconstruction. | `announcement_only` F1 & Jaccard drop from `1.0000` (`B0, B1`) to `0.0000` (`B2, B3`). | **Supported** (narrowed strictly to explicit `neighbours` disclosure). | [graph_reconstruction_study_summary.csv](../results/graph_reconstruction_study_summary.csv) |
| `B3` defends against passive cross-epoch traffic correlation. | `exact_traffic` & `approximate_traffic` F1 are identical across `B0–B3` (`0.6532` at `N=10`, `0.2347` at `N=100`, `jitter=0.0`). | **Unsupported / Refuted** by repository data. | [correlation_study_transitions.csv](../results/correlation_study_transitions.csv) |
| Increasing mesh scale dilutes unique exact traffic fingerprints. | At `jitter=0.0`, `exact_traffic` F1 falls `0.6532 (10N) -> 0.2986 (50N) -> 0.2347 (100N)`. | **Supported** (driven by signature collisions under unique-match rule). | [correlation_study_summary.csv](../results/correlation_study_summary.csv) |
| Approximate timing tolerance (`δ`) demonstrates robustness against jitter. | Zero intra-node intervals make `approximate_traffic` identical (`max diff = 0.0`) at `jitter=0.0` and `0.2`. | **Unsupported** (artifact of single-timestamp forwarding logs). | [src/dconn/flooding.py](../src/dconn/flooding.py), [src/dconn/correlation.py](../src/dconn/correlation.py) |
| Privacy controls incur zero physical BLE latency or byte overhead. | Flooding ignores announcements; `estimated_bytes=None`; RF/MAC layers unmodeled. | **Unsupported** (valid only inside abstract flood layer). | [src/dconn/simulation.py](../src/dconn/simulation.py), [src/dconn/metrics.py](../src/dconn/metrics.py) |

---

## 4. Future Work Priorities

1. Persist canonical communication-performance and analytical byte-size overhead results across `B0–B3`.
2. Evaluate varying per-epoch sources (`source != 0`) and multi-packet workloads generating non-zero intra-node intervals (`Δt > 0`).
3. Implement and benchmark a passive `TTL`-causality topology inference attack on `B2`/`B3`.
4. Extend experiments to `20–30` seeds, sparse topologies, and physical BLE prototype validation with synchronized link-layer RPA rotation, alongside a verified academic literature review.
