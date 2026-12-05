# Experimental Methodology

**Implementation Modules:** [src/dconn/](../src/dconn) · **Experiment Scripts:** [experiments/](../experiments) · **Canonical Outputs:** [results/](../results)

---

## 1. Research Design

DConn employs a deterministic, simulation-based comparative experimental design across a $2 \times 2$ factorial combination of two privacy controls—dynamic application identity and restricted neighbour disclosure—under matched network topologies, seeds, and timing parameters. All experiments isolate passive-observer evidence prior to evaluator metric calculation.

---

## 2. Network Topology Generation

Implemented in `generate_mesh_topology` ([src/dconn/topology.py](../src/dconn/topology.py)):
- Nodes $0, 1, \dots, N-1$ are assigned normalized 2D display coordinates $(x, y) \in [0, 1)^2$ via `random.Random(seed)`.
- A spanning chain $(i, i+1)$ for $0 \le i < N-1$ guarantees single-component connectivity.
- Every non-adjacent pair $(i, j)$ with $j \ge i + 2$ is added independently with probability `extra_edge_probability` (default `0.15`).
- Topologies are undirected, static across epochs, and identical across `B0–B3` for a given `(node_count, seed)`.

---

## 3. Discrete-Event Flooding Model

Implemented in `simulate_flood` ([src/dconn/flooding.py](../src/dconn/flooding.py)) using `SimPy`:
- Flooding initiates from `source = 0` at `env.now = 0.0` with initial hop budget `ttl` (`10` in canonical studies).
- Each node maintains a per-message `seen` set for duplicate suppression (`duplicate_drops` counts redundant arrivals).
- Upon receiving a packet for the first time with `remaining_ttl > 0`, a node spawns `env.process(transmit(receiver, neighbour, remaining_ttl - 1))` as separate **per-neighbour forwarding events** for every neighbour except the incoming `sender` (physical BLE radio broadcast semantics are not modeled).
- Inside `transmit`, the event record `{"message_id", "sender", "receiver", "ttl", "time": env.now}` is appended immediately **before** `yield env.timeout(actual_delay)`.
- `actual_delay` equals `transmission_delay` when `timing_jitter == 0.0`, or `transmission_delay + rng.uniform(-timing_jitter, timing_jitter)` using `random.Random(timing_seed)` when `timing_jitter > 0.0`, subject to `0.0 <= timing_jitter <= transmission_delay`.

---

## 4. Dynamic Identity Generation

Implemented in `generate_dynamic_identity` ([src/dconn/identity.py](../src/dconn/identity.py)) and `generate_simulation_secrets` ([src/dconn/simulation.py](../src/dconn/simulation.py)):
- **Algorithm:** `HMAC-SHA256` keyed by each simulated node's own deterministic secret (`node_secrets[node] = sha256(f"DConn-simulation:{seed}:{node}").digest()`, passed to `generate_dynamic_identity`'s `shared_secret` parameter, $\ge 16$ bytes). Peers do **not** share one common secret, and key exchange, distribution, synchronization, and re-keying are not implemented or evaluated.
- **Domain Separation:** Uses explicit context tag `b"DConn/application-identity/v1"`.
- **Epoch Encoding:** 64-bit unsigned big-endian integer (`epoch.to_bytes(8, byteorder="big")`, enforcing `epoch >= 0`).
- **Output Representation:** First `16` bytes (`identity_bytes = 16`, 128 bits) formatted as a 32-character lowercase hexadecimal string used for that node's pseudonym generation. Uniqueness across all nodes in a run is verified (`Visible identity collision detected` check).

---

## 5. Restricted Neighbour Disclosure

Implemented in `generate_announcement_id` and `create_announcement` ([src/dconn/neighbour_policy.py](../src/dconn/neighbour_policy.py)), `simulate_privacy_scenario` ([src/dconn/simulation.py](../src/dconn/simulation.py)), and `ObserverAnnouncement` ([src/dconn_api/schemas.py](../src/dconn_api/schemas.py)):
- `generate_announcement_id` computes an independent 16-byte token from the node's own deterministic secret (`node_secrets[node]`) using `HMAC-SHA256` with domain separation tag `b"DConn/announcement-identity/v1"` and 64-bit big-endian `epoch` (`0 <= epoch < 2**64`).
- `create_announcement()` returns `{"announcement_id": hex_str, "epoch": epoch, "protocol_version": 1}`.
- Inside `simulate_privacy_scenario()` and API `ObserverAnnouncement` serialization, restricted announcements (`B2`, `B3`) expose `{"identity": announcement_id, "epoch": epoch, "protocol_version": 1, "announcement_id": announcement_id}` with `neighbours` omitted. Ordinary announcements (`B0`, `B1`) serialize `{"identity": visible_id, "epoch": epoch, "neighbours": [visible_id_nb, ...]}`.

---

## 6. Four Experimental Configurations (`B0–B3`)

Defined in `SCENARIOS` ([src/dconn/experiments.py](../src/dconn/experiments.py)):

| Scenario | Application identity | Neighbour disclosure |
| :--- | :--- | :--- |
| **B0** | Static | Ordinary |
| **B1** | Dynamic | Ordinary |
| **B2** | Static | Restricted |
| **B3** | Dynamic | Restricted |

- **Static application identity:** `stable-node-{node_id}`.
- **Dynamic application identity:** Per-epoch `generate_dynamic_identity(node_secrets[node], epoch)`.
- **Ordinary neighbour disclosure:** Announcement includes sorted visible identities of 1-hop neighbours.
- **Restricted neighbour disclosure:** Minimum-disclosure token only (`neighbours` omitted).

---

## 7. Observer and Evaluator Separation

Enforced at two layers:
1. **Engine Layer ([src/dconn/simulation.py](../src/dconn/simulation.py), [src/dconn/observer.py](../src/dconn/observer.py)):** `observe_transmissions` receives only `observer_events` (without `receiver`) and `announcements`. `ground_truth_edges` and `identity_to_node` are returned separately in `PrivacySimulationResult` and accessed only during metric evaluation.
2. **API Layer ([src/dconn_api/sanitizer.py](../src/dconn_api/sanitizer.py), [src/dconn_api/schemas.py](../src/dconn_api/schemas.py)):** Requests with `perspective="observer"` project strictly into `ConfigDict(extra="forbid")` schemas (`ObserverSimulationResponse`, `ObserverIdentityInvestigationResponse`), sorting nodes by `visible_id` rather than internal node index and refusing to attach `announcement_id` tokens to `ObserverNode` in `B2`/`B3`.

---

## 8. Implemented Identity Correlation Attacks

Implemented in [src/dconn/correlation.py](../src/dconn/correlation.py) and executed across consecutive epoch pairs $(e_k, e_{k+1})$ by `evaluate_multi_epoch_correlations` ([src/dconn/experiments.py](../src/dconn/experiments.py)):

1. **Direct Identity Matching (`correlate_direct_identities`):** Predicts `(id, id)` for every visible sender identifier present in both consecutive epochs.
2. **Exact Traffic Fingerprint Matching (`correlate_epochs`):** Summarizes each visible sender's events in an epoch as `(tx_count, tuple(ttl_sequence), tuple(round(time, 6)))` ordered by `(timestamp, ttl)`. Links `(prev_id, curr_id)` iff that exact signature appears for exactly one identity in the previous epoch and one in the current epoch.
3. **Approximate Traffic Fingerprint Matching (`correlate_epochs_approximate`):** Computes inter-transmission intervals `round(t[i] - t[i-1], 6)` and discards absolute start timestamps. Matches `(prev_id, curr_id)` iff `tx_count` matches, `ttl_sequence` matches, every interval pair satisfies `abs(prev_gap - curr_gap) <= timing_tolerance`, and the match is mutually unique (one-to-one).

---

## 9. Implemented Graph Reconstruction Attack

Implemented in `observe_transmissions` ([src/dconn/observer.py](../src/dconn/observer.py)):
- Iterates over public `announcements`; if an announcement contains a non-empty `neighbours` list, adds undirected edge `tuple(sorted((identity, neighbour)))` to `inferred_edges`.
- Does **not** infer graph edges from flooding timestamps or TTL values.

---

## 10. Evaluation Metrics

Implemented in [src/dconn/correlation.py](../src/dconn/correlation.py) and [src/dconn/metrics.py](../src/dconn/metrics.py):

- **Identity Correlation (`evaluate_correlations`):**
  Let $P$ be predicted cross-epoch links and $T$ be true cross-epoch pairs observed in both epochs (`previous_identity_to_node[p] == current_identity_to_node[c]`):
  $$\text{Precision} = \begin{cases} \frac{|P \cap T|}{|P|} & \text{if } |P| > 0 \\ 0.0 & \text{otherwise} \end{cases}, \quad \text{Recall} = \begin{cases} \frac{|P \cap T|}{|T|} & \text{if } |T| > 0 \\ 0.0 & \text{otherwise} \end{cases}$$
  $$F_1 = \begin{cases} \frac{2 \cdot \text{Precision} \cdot \text{Recall}}{\text{Precision} + \text{Recall}} & \text{if } \text{Precision} + \text{Recall} > 0 \\ 0.0 & \text{otherwise} \end{cases}$$
- **Graph Reconstruction (`calculate_graph_reconstruction_metrics`):**
  Observer `inferred_edges` are mapped post-hoc via `identity_to_node` to internal undirected node pairs $E_{\text{inf}}$ and compared against $E_{\text{true}}$:
  $$\text{Precision} = \begin{cases} \frac{\text{TP}}{\text{TP} + \text{FP}} & \text{if } \text{TP} + \text{FP} > 0 \\ 0.0 & \text{otherwise} \end{cases}, \quad \text{Recall} = \begin{cases} \frac{\text{TP}}{\text{TP} + \text{FN}} & \text{if } \text{TP} + \text{FN} > 0 \\ 0.0 & \text{otherwise} \end{cases}$$
  $$F_1 = \begin{cases} \frac{2 \cdot \text{Precision} \cdot \text{Recall}}{\text{Precision} + \text{Recall}} & \text{if } \text{Precision} + \text{Recall} > 0 \\ 0.0 & \text{otherwise} \end{cases}, \quad \text{Jaccard} = \begin{cases} \frac{\text{TP}}{|E_{\text{inf}} \cup E_{\text{true}}|} & \text{if } |E_{\text{inf}} \cup E_{\text{true}}| > 0 \\ 1.0 & \text{otherwise} \end{cases}$$
- **Delivery Ratio (`calculate_delivery_ratio`):** Fraction of TTL-reachable nodes from `source` (`shortest_path_length <= ttl`) present in `flood_result.delivered_nodes`.
- **Latency Statistics (`calculate_latency_statistics`):** `mean_latency`, `median_latency`, and `p95_latency` computed across delivered non-source nodes (`delivery_times[node]` excluding `source`, or `None` if 0 non-source nodes delivered).
- **Duplicate Drops:** `flood_result.duplicate_drops` (count of packets arriving at already-seen receivers).
- **Transmission Count (`calculate_communication_overhead`):** `len(flood_result.transmissions)` (`estimated_bytes` is `None` unless an explicit `packet_size_bytes` integer is passed). Note: `experiments/run_correlation_study.py` and `experiments/run_graph_reconstruction_study.py` persist only privacy metrics in canonical `results/*.csv`; communication-performance metrics are available only from live `src/dconn/` / API evaluations.

---

## 11. Experiment Parameters

| Study Script | Seeds | Node Counts | Epochs | TTL | Delay | Timing Jitter | Extra Edge Prob. | Tolerance (`δ`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `experiments/run_correlation_study.py` | `(11, 22, 33, 44, 55)` | `(10, 50, 100)` | `(0, 1, 2, 3, 4)` | `10` | `1.0` | `(0.0, 0.2)` | `0.15` (default) | `0.45` |
| `experiments/run_graph_reconstruction_study.py` | `(11, 22, 33, 44, 55)` | `(10, 50, 100)` | `1` | `10` | `1.0` | `0.0` (default) | `0.15` (default) | N/A |

- Per-run timing seed in `run_correlation_study.py`: `timing_seed = 1000 + seed`, with epoch seed `timing_seed + epoch`.
- Transition counts in correlation study: `4 transitions * 5 seeds * 3 sizes * 2 jitters * 4 scenarios * 3 attacks = 1,440` rows (`results/correlation_study_transitions.csv`).
- Graph study runs: `5 seeds * 3 sizes * 4 scenarios = 60` rows (`results/graph_reconstruction_study_runs.csv`).

---

## 12. Reproducibility

Every stochastic operation (graph layout/edges, per-node simulation secrets, and timing jitter draws) takes explicit integer seeds (`seed`, `timing_seed`) via Python `random.Random` and `hashlib.sha256`—no global unseeded PRNG calls are used in `src/dconn/`. Deterministic behaviour is verified across unit and API parity tests (`tests/test_timing_variation.py`, `tests/test_api_parity.py`).

---

## 13. Data-Generation Workflow

1. `python experiments/run_correlation_study.py` generates `results/correlation_study_transitions.csv` (1,440 data rows), aggregates per-seed means into `results/correlation_study_seed_means.csv` (360 data rows), and summarizes mean/std across seeds into `results/correlation_study_summary.csv` (72 data rows).
2. `python experiments/run_graph_reconstruction_study.py` generates `results/graph_reconstruction_study_runs.csv` (60 data rows) and `results/graph_reconstruction_study_summary.csv` (12 data rows).
3. `python experiments/generate_visualizations.py` reads the two summary CSVs and exports 7 static 300 DPI PNG plots under `results/figures/`.
4. Interactive custom studies run via the workbench API persist strictly under `results/processed/custom_runs/` so canonical CSV datasets remain unmodified.
