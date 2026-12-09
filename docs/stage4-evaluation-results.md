# DConn — Stage 4 Experimental Evaluation Results

**Related Implementation:** [experiments/run_stage4_workload_correlation.py](../experiments/run_stage4_workload_correlation.py), [experiments/run_stage4_ttl_inference.py](../experiments/run_stage4_ttl_inference.py), [experiments/generate_stage4_visualizations.py](../experiments/generate_stage4_visualizations.py)  
**Stage 4 Outputs:** [results/stage4/](../results/stage4) *(canonical `results/*.csv` and `results/figures/*.png` remain untouched)*

---

## 1. Experimental Scope and Methodology

Stage 4 evaluates the two implemented application-layer privacy controls—**epoch-based dynamic HMAC-SHA256 pseudonyms** and **restricted neighbour-list announcements**—across all four factorial scenarios (`B0–B3`) using multi-message discrete-event workloads and all five implemented passive observer attacks:

| Scenario | Application Identity | Neighbour Disclosure | Role in Evaluation |
| :--- | :--- | :--- | :--- |
| **B0** | Static (`stable-node-{i}`) | Ordinary (`neighbours` disclosed) | Unprotected baseline |
| **B1** | Dynamic (HMAC-SHA256 per epoch) | Ordinary (`neighbours` disclosed) | Dynamic identity isolation |
| **B2** | Static (`stable-node-{i}`) | Restricted (`announcement_id` token only) | Restricted disclosure isolation |
| **B3** | Dynamic (HMAC-SHA256 per epoch) | Restricted (`announcement_id` token only) | Combined application-layer protection |

### Attacks Evaluated
1. **Direct Identity Matching (`direct`):** Exact `sender` string persistence across consecutive epochs (`correlate_direct_identities`).
2. **Exact Traffic Correlation (`exact_traffic` & `exact_message_aware`):** Exact per-sender `(tx_count, ttl_sequence, timestamps)` matching (`correlate_epochs` and `correlate_workload_epochs_exact`).
3. **Approximate Traffic Correlation (`approximate_traffic` & `approximate_message_aware`):** Timestamp-shifted interval matching within tolerance `δ` (`correlate_epochs_approximate` and `correlate_workload_epochs_approximate`).
4. **Announcement-Only Graph Reconstruction (`announcement_only`):** Explicit `announcement["neighbours"]` edge extraction (`observe_transmissions`), evaluated strictly against `physical_graph_edges`.
5. **TTL-Causality Candidate Inference (`ttl_causality`):** Passive causal parent-set construction over `{"sender", "message_id", "ttl", "time"}` under `unique_candidate_only`, `ambiguity_bounded (K=2)`, and `all_candidates` modes (`infer_edges_ttl_causality`), evaluated separately against two distinct targets:
   - **Target 1 (`first_arrival_forwarding_edges`):** Evaluator-only first-arrival forwarding links recorded when receivers accept their first message copy.
   - **Target 2 (`physical_graph_edges`):** Complete undirected `NetworkX` topology edges.

---

## 2. Experimental Parameters and Explicit Assumptions

### Shared Configuration
- **Random Seeds (`5`):** `11, 22, 33, 44, 55` (`timing_seed = 1000 + seed`, `workload_seed = 2000 + seed`, `epoch_timing_seed = timing_seed + epoch`).
- **Network Sizes (`3`):** `10, 50, 100` nodes via `generate_mesh_topology` (`extra_edge_probability = 0.15`).
- **Flooding Parameters:** `ttl = 10`, `transmission_delay = 1.0`, `timing_jitter ∈ {0.0, 0.2}`.

### Study A — Multi-Message Workload Correlation ([run_stage4_workload_correlation.py](../experiments/run_stage4_workload_correlation.py))
- **Epochs:** `0, 1, 2, 3, 4` (`4` consecutive cross-epoch transitions).
- **Messages per Epoch:** `num_messages = 6` staggered via formulaic `compute_non_overlapping_slot_stride()` (`guard = 1.0`, `injection_jitter = timing_jitter`), ensuring non-zero inter-burst intervals (`non_zero_sender_fraction` = `0.9600` at `N=10`, `1.0000` at `N=50, 100`).
- **Workload Regimes (Separately Identified):**
  - `stationary`: Holds topology, message count (`6`), source sequence, `ttl` (`10`), and nominal injection slots identical across epochs; sweeps approximate timing tolerances `δ ∈ {0.05, 0.25, 0.45}`.
  - `varying_sources`: Varies **source node selection only** per epoch (`workload_seed + epoch`) while holding `num_messages = 6` and `ttl = 10` fixed; evaluated at `δ = 0.45`.
- **Outputs:** `workload_correlation_transitions.csv` (`6,720` rows), `workload_correlation_seed_means.csv` (`1,680` rows), `workload_correlation_summary.csv` (`336` rows).

### Study B — TTL-Causality Topology Inference ([run_stage4_ttl_inference.py](../experiments/run_stage4_ttl_inference.py))
- **Scope:** `epoch = 1`, `num_messages ∈ {1, 6}`, `timing_jitter ∈ {0.0, 0.2}`, exact simulation-matched causal delay window `[1.0 - jitter, 1.0 + jitter]`.
- **Inference Modes:** `unique_candidate_only` (`|P(v)| = 1`), `ambiguity_bounded` (`1 <= |P(v)| <= 2`), `all_candidates` (`|P(v)| >= 1`), alongside `announcement_only` (recorded once per independent `(scenario, node_count, seed)` configuration with `num_messages` and `timing_jitter` left blank/`NaN`, since presence announcements do not depend on flooding parameters).
- **Outputs:** `ttl_inference_runs.csv` (`1,500` rows: `1,440` `ttl_causality` + `60` `announcement_only`), `ttl_inference_seed_means.csv` (`1,500` rows), `ttl_inference_summary.csv` (`300` rows: `288` `ttl_causality` + `12` `announcement_only`).

### Critical Methodological Assumptions
1. **Observable `message_id`:** Both message-grouped correlation and TTL-causality grouping rely on `message_id` remaining visible in `observer_events`. If future protocols blind or encrypt `message_id` per hop, these attacks would degrade substantially.
2. **Sender-Level Interval Metric:** `non_zero_sender_fraction_mean` (`compute_non_zero_interval_fraction`) measures the fraction of *observed senders* exhibiting at least one strictly positive consecutive timestamp gap (`senders_with_nonzero_gap / observed_senders`), **not** the fraction of individual intervals.
3. **Abstract `SimPy`/`NetworkX` Simulator:** Physical BLE advertising channels (`37/38/39`), RF contention/collisions, 31-byte MTU limits, link-layer MAC/RPA addresses, key distribution, and hardware radio tests are outside the simulator scope. Simulation results do **not** establish physical Bluetooth hardware performance.
4. **Candidate Links Are Not Physical Proof:** TTL-causality outputs represent plausible causal transitions within `[min_delay, max_delay]`, **never** confirmed physical graph adjacency.

---

## 3. Main Empirical Findings

### A. Identity Correlation Across `B0–B3` (`results/stage4/workload_correlation_summary.csv`)

- **Scenario Symmetry:** Across all workload configurations, `B0 == B2` and `B1 == B3` for every correlation metric, and traffic-fingerprint attacks (`exact_*`, `approximate_*`) produce identical metrics across all four scenarios `B0–B3` (`direct` drops from `F1 = 1.0000` in `B0, B2` to `0.0000` in `B1, B3`).
- **Flattened vs. Message-Aware Equivalence Under Guarded Slots:** Because `compute_non_overlapping_slot_stride()` keeps consecutive flood waves strictly separated in time, flattened `exact_traffic`/`approximate_traffic` and message-aware `exact_message_aware`/`approximate_message_aware` match closely under these non-overlapping schedules while eliminating the Stage 0 zero-interval artifact.

**Table 1 — Stationary Multi-Message Workload (`M = 6`, `B1`/`B3`, 5-seed `mean ± std` F1-score):**

| Attack (`timing_tolerance`) | `jitter` | `N = 10` | `N = 50` | `N = 100` |
| :--- | :---: | :---: | :---: | :---: |
| `direct` | `0.0 / 0.2` | `0.0000 ± 0.0000` | `0.0000 ± 0.0000` | `0.0000 ± 0.0000` |
| `exact_message_aware` | `0.0` | `0.9750 ± 0.0559` | `0.9732 ± 0.0095` | `0.8199 ± 0.0347` |
| `exact_message_aware` | `0.2` | `0.0000 ± 0.0000` | `0.0000 ± 0.0000` | `0.0000 ± 0.0000` |
| `approximate_message_aware` (`δ=0.05`) | `0.2` | `0.0727 ± 0.0996` | `0.0000 ± 0.0000` | `0.0000 ± 0.0000` |
| `approximate_message_aware` (`δ=0.25`) | `0.2` | `0.2186 ± 0.1466` | `0.1222 ± 0.0459` | `0.1379 ± 0.0289` |
| `approximate_message_aware` (`δ=0.45`) | `0.2` | `0.6022 ± 0.1682` | `0.5748 ± 0.0846` | `0.4918 ± 0.0895` |

- **Timing Jitter & Tolerance Trade-Off:** Under `jitter = 0.2`, `exact_message_aware` F1 drops from `0.9750 / 0.9732 / 0.8199` to `0.0000`, whereas `approximate_message_aware` shows genuine non-zero interval tolerance sensitivity (`0.0000 -> 0.1379 -> 0.4918` F1 at `N=100` across `δ = 0.05 -> 0.25 -> 0.45`). Recovery remains below `1.0` at `δ = 0.45` because combined hop/injection jitter drifts exceeding `0.45` and jitter-induced shortest-path tie-break swaps alter per-message `ttl_sequence`.
- **Varying-Source Non-Stationarity (`varying_sources`, `δ = 0.45`):** When originating sources change per epoch, positional `(tx_count, ttl_sequence)` stability disappears: F1 falls to `0.0273 ± 0.0407` (`N=10`, both jitters), `0.0185 ± 0.0157` / `0.0038 ± 0.0053` (`N=50`, `j=0.0 / 0.2`), and `0.0329 ± 0.0133` / `0.0167 ± 0.0084` (`N=100`, `j=0.0 / 0.2`). For approximate correlation (`δ = 0.45`), precision drops sharply (`0.0500–0.2056`), while exact attacks drop to `0.0000` precision under `varying_sources`, confirming empirically that positional matching after removing `message_id` produces **accidental false-positive matches** between unrelated bursts when sources vary.

### B. Topology Reconstruction: Announcement-Only vs. TTL-Causality (`results/stage4/ttl_inference_summary.csv`)

- **`announcement_only` (`physical_graph_edges`):** `F1 = 1.0000` (`Jaccard = 1.0000`) in `B0, B1` and `0.0000` in `B2, B3` across all `N` and `M`.
- **`ttl_causality` Uniform Leakage Across `B0–B3`:** TTL-causality produces identical results in `B0`, `B1`, `B2`, and `B3` because intra-epoch pseudonyms remain fixed across messages in an epoch and `observer_events` expose `(sender, message_id, ttl, time)`.

**Table 2 — TTL-Causality Candidate Inference (`B3`, `M = 6` Messages, 5-seed `mean ± std`):**

| `N` | `jitter` | Mode | Target 1: First-Arrival Forwarding (`P / R / F1 / Jaccard`) | Target 2: Full Physical Graph (`P / R / F1 / Jaccard`) | Mean `|P(v)|` | Unique Fraction |
| :---: | :---: | :--- | :---: | :---: | :---: | :---: |
| `10` | `0.0` | `unique_candidate_only` | `1.000 / 0.859 / 0.923 / 0.859` | `1.000 / 0.838 / 0.911 / 0.838` | `2.08` | `0.3065` |
| `10` | `0.2` | `unique_candidate_only` | `1.000 / 0.878 / 0.934 / 0.878` | `1.000 / 0.869 / 0.929 / 0.869` | `1.76` | `0.3975` |
| `10` | `0.2` | `all_candidates` | `0.455 / 0.983 / 0.619 / 0.449` | `0.459 / 0.983 / 0.623 / 0.454` | `1.76` | `0.3975` |
| `50` | `0.0` | `unique_candidate_only` | `1.000 / 0.296 / 0.455 / 0.296` | `1.000 / 0.227 / 0.369 / 0.227` | `10.72` | `0.1773` |
| `50` | `0.2` | `unique_candidate_only` | `1.000 / 0.319 / 0.483 / 0.319` | `1.000 / 0.249 / 0.398 / 0.249` | `6.29` | `0.1967` |
| `50` | `0.2` | `ambiguity_bounded (K=2)` | `0.815 / 0.415 / 0.549 / 0.378` | `0.822 / 0.326 / 0.466 / 0.305` | `6.29` | `0.1967` |
| `50` | `0.2` | `all_candidates` | `0.172 / 1.000 / 0.294 / 0.172` | `0.207 / 0.932 / 0.338 / 0.203` | `6.29` | `0.1967` |
| `100` | `0.0` | `unique_candidate_only` | `1.000 / 0.225 / 0.367 / 0.225` | `1.000 / 0.113 / 0.204 / 0.113` | `16.72` | `0.1613` |
| `100` | `0.2` | `unique_candidate_only` | `1.000 / 0.228 / 0.371 / 0.228` | `1.000 / 0.120 / 0.214 / 0.120` | `9.35` | `0.1723` |
| `100` | `0.2` | `ambiguity_bounded (K=2)` | `0.893 / 0.257 / 0.398 / 0.249` | `0.902 / 0.137 / 0.237 / 0.135` | `9.35` | `0.1723` |
| `100` | `0.2` | `all_candidates` | `0.122 / 1.000 / 0.218 / 0.122` | `0.183 / 0.789 / 0.297 / 0.174` | `9.35` | `0.1723` |

- **Effect of Multi-Source Messages (`M=1` vs. `M=6`):** At `N = 100, jitter = 0.2`, single-source flooding (`M = 1`) yields `unique_candidate_only` physical recall `0.0218` (`F1 = 0.0426`) vs. forwarding-tree recall `0.1818` (`F1 = 0.3040`), because duplicate-suppressed cross-edges never produce causal transitions. Using `M = 6` distinct sources raises physical recall to `0.1202` (`F1 = 0.2145`), yet wavefront crowding (`mean |P(v)| = 9.35`) keeps most hops ambiguous (`unique_candidate_fraction = 0.1723`).
- **Wavefront Precision–Recall Trade-Off:** `all_candidates` achieves `1.0000` recall on `first_arrival_forwarding_edges` at `N=50, 100` (all true forwarding parents fall inside `[1.0 - j, 1.0 + j]`), but dense BFS concurrency collapses precision to `0.1724` (`N=50`) and `0.1222` (`N=100`). Timing jitter (`0.2`) actually *reduces* `mean |P(v)|` (`16.72 -> 9.35` at `N=100, M=6`) by partially desynchronizing wavefront siblings.

---

## 4. Comparison of Privacy Mechanisms & Hypothesis Assessment

| Hypothesis | Assessment | Evidence Summary (Stage 4) |
| :--- | :--- | :--- |
| **H1:** Dynamic pseudonyms reduce direct identity correlation. | **Supported** (within model) | `direct` F1 drops `1.0000` (`B0, B2`) -> `0.0000` (`B1, B3`) across all `N`, jitters, and regimes. Assumes external link-layer RPA privacy. |
| **H2:** Dynamic pseudonyms alone do not eliminate traffic correlation. | **Supported** | Stationary `B1` retains `F1 = 0.9750 / 0.9732 / 0.8199` (`exact`, `j=0.0`) and `0.6022 / 0.5748 / 0.4918` (`approx`, `j=0.2, δ=0.45`), identical to `B0`. |
| **H3:** Restricted neighbour disclosure reduces announcement-based graph reconstruction. | **Supported** | `announcement_only` F1 and Jaccard drop `1.0000` (`B0, B1`) -> `0.0000` (`B2, B3`). Holds strictly for explicit `neighbours[]` disclosure. |
| **H4:** Combining dynamic identities and restricted neighbour disclosure (`B3`) reduces observer success across all evaluated attack categories. | **Partially supported** (Refuted for residual attacks) | `B3` eliminates `direct` and `announcement_only` leakage (`0.0000`), **but fails to reduce** stationary traffic correlation (`0.4918` F1 at `N=100, j=0.2, δ=0.45`) and **fails to prevent** passive TTL-causality candidate leakage (`0.3710` forwarding F1 / `0.2145` physical F1 at `N=100, M=6, j=0.2`). |

---

## 5. Limitations and Threats to Validity

1. **Observable `message_id` Assumption:** Both message-aware signature grouping and TTL-causality grouping rely on cleartext `message_id` correlation per flood.
2. **Dense Mesh Topology Bias:** `extra_edge_probability = 0.15` creates high-degree meshes (`770–856` edges at `N=100`) where small diameter amplifies wavefront parent ambiguity (`mean |P(v)|` up to `17.22` at `N=100, M=1, jitter=0.0`). Sparse geometric BLE topologies were not tested in canonical Stage 4 grids.
3. **Silent Leaves & Non-Tree Edges:** Degree-1 leaves emit zero forwarding events when not acting as sources, and redundant cross-edges silenced by `seen` duplicate drops remain invisible to TTL-causality under finite source budgets.
4. **Varying-Workload Scope:** `varying_sources` alters source identities per epoch while keeping `num_messages = 6` and `ttl = 10` fixed.
5. **Abstract Channel Model:** Per-neighbour logging, unbounded processing, and absent BLE RF interference, key exchange, and link-layer RPA rotation limit external generalization to physical Bluetooth hardware.

---

## 6. Visualizations ([results/stage4/figures/](../results/stage4/figures))

1. [attack_overview_b0_to_b3.png](../results/stage4/figures/attack_overview_b0_to_b3.png): Comparative F1 across `B0–B3` for all attack categories (`N=50, M=6, jitter=0.2`).
2. [workload_correlation_by_size.png](../results/stage4/figures/workload_correlation_by_size.png): `B3` traffic correlation across `N=10, 50, 100` comparing `stationary` vs. `varying_sources` regimes.
3. [workload_tolerance_sensitivity.png](../results/stage4/figures/workload_tolerance_sensitivity.png): `approximate_message_aware` sensitivity across `δ ∈ {0.05, 0.25, 0.45}` (`jitter = 0.0` vs. `0.2`).
4. [ttl_inference_targets_comparison.png](../results/stage4/figures/ttl_inference_targets_comparison.png): Separate Target 1 (`First-Arrival Forwarding`) vs. Target 2 (`Physical Graph Edges`) F1 across TTL inference modes (`B3, M=6`).
5. [ttl_ambiguity_diagnostics.png](../results/stage4/figures/ttl_ambiguity_diagnostics.png): Wavefront `mean |P(v)|` and `unique_candidate_fraction` across `N = 10, 50, 100` (`M = 1` vs. `M = 6`, `jitter = 0.0` vs. `0.2`).
