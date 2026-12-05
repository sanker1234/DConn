# Known Limitations and Future Work

This document records the technical, experimental, and physical-deployment boundaries identified during the audit of the current DConn implementation.

---

## 1. Current Implementation Limitations

1. **Zero Intra-Node Inter-Transmission Intervals (`src/dconn/flooding.py`):**
   When a node receives a message for the first time, `simulate_flood` spawns `transmit()` processes for every eligible neighbour at the same simulation timestamp (`env.now`) and logs `{"time": env.now}` *before* yielding `env.timeout(actual_delay)`. As a result, all sibling transmissions initiated by a given forwarding node share the exact same timestamp, making every intra-node inter-transmission interval equal to `0.0`.
2. **Insensitivity of `approximate_traffic` to Timing Jitter and Tolerance (`src/dconn/correlation.py`):**
   Because `correlate_epochs_approximate` discards absolute start timestamps and compares zero-valued intra-node intervals against `<= timing_tolerance`, its matching decisions are invariant to `timing_jitter` (`0.0` vs. `0.2`) and insensitive to `timing_tolerance >= 0` on single-message floods.
3. **No Defense Against Traffic-Fingerprint Correlation:**
   Neither epoch-based HMAC identity rotation (`B1`) nor restricted neighbour disclosure (`B2`, `B3`) alters packet counts, TTL sequences, or forwarding timestamps. Traffic-fingerprint correlation scores are therefore identical across `B0–B3`.
4. **Graph Reconstruction Uses Only Disclosed Neighbour Lists (`src/dconn/observer.py`):**
   `observe_transmissions` infers topology links exclusively from `announcement["neighbours"]`, causing `B0/B1` vs. `B2/B3` to behave as a binary toggle (`F1 = 1.0000` vs. `0.0000`) under the current attacker.
5. **TTL-Based and Timing-Based Graph Inference Are Not Implemented:**
   Even when announcements omit neighbour lists (`B2`, `B3`), `observer_events` expose `(sender, ttl, time)` from which parent-child hop relationships `(u, ttl=k, t_u) -> (v, ttl=k-1, t_v)` could be approximated. That inference vector is not yet modeled.
6. **Announcements Are Decoupled from Simulated Flooding Performance (`src/dconn/simulation.py`):**
   Presence announcements are generated outside `simulate_flood`; they do not consume bandwidth, add queuing delay, or interact with flooding traffic.
7. **Incomplete Communication Overhead and Key-Management Modeling (`src/dconn/metrics.py`, `src/dconn/simulation.py`):**
   `calculate_communication_overhead` measures transmission counts only (`estimated_bytes=None` by default) and omits payload byte sizes (`announcement_id` vs. variable-length neighbour lists), HMAC compute overhead, and key-management traffic. Key exchange, distribution, synchronization, and re-keying are not implemented or evaluated; each simulated node simply receives its own deterministic secret via `generate_simulation_secrets()`.

---

## 2. Experimental Coverage Limitations

8. **Static Workload Repeated Across Epochs (`src/dconn/experiments.py`):**
   `run_multi_epoch_suite` replays the same topology, `source=0`, `ttl=10`, and single-message abstract mesh flood in every epoch `0..4`. Repeating identical traffic structures artificially preserves `(tx_count, ttl_sequence)` signatures across epochs at `timing_jitter=0.0`.
9. **Limited Seed, Topology, and Performance Coverage (`experiments/`):**
   - Canonical CSVs evaluate only 5 seeds (`11, 22, 33, 44, 55`), 3 network sizes (`10, 50, 100`), a single `extra_edge_probability=0.15` (producing dense meshes averaging ~15.4–17.1 edges per node at `N=100`, where ground-truth edge counts span `770–856`), and two jitter settings (`0.0, 0.2`).
   - Canonical CSV datasets under `results/` do not persist communication-performance measurements (`delivery_ratio`, latency percentiles, `duplicate_drops`, or `transmissions`), so canonical studies alone do not establish multi-seed statistical performance preservation.
10. **No Formal Literature Bibliography Compiled:**
    The repository contains no verified external citations or baselines from published BLE Mesh privacy papers yet.

---

## 3. Physical Deployment Limitations

11. **Abstract `SimPy`/`NetworkX` Model vs. Physical BLE Mesh Hardware:**
    - Physical BLE advertising channels (`37/38/39`), RF interference, packet collisions, physical BLE broadcast radio semantics (`simulate_flood` logs per-neighbour forwarding events rather than a single physical wireless broadcast), 31-byte advertising payload limits, segmentation, and packet loss are not modeled.
    - **Link-Layer Address Privacy (External Requirement):** BLE Mesh key hierarchies (`NetKey`, `AppKey`, `IV Index`) and Bluetooth Core link-layer Resolvable Private Addresses (RPAs) are **not represented** by the simulator, and synchronized RPA rotation is neither implemented nor tested. Link-layer address privacy is an external requirement for any future physical BLE deployment.
    - **No Physical Hardware Validation:** No physical BLE microcontrollers, RF sniffers, or over-the-air testbed measurements have been conducted.

---

## 4. Future Research Directions

1. **Canonical Performance & Analytical Overhead Benchmark:** Export `delivery_ratio`, latency statistics, `duplicate_drops`, transmission counts, and analytical payload byte overhead (`ordinary_list` vs. `minimum_disclosure_token`) across `B0–B3` into canonical CSV results.
2. **Dynamic Multi-Source / Multi-Message Workloads:** Vary originating sources and multi-packet sequences across epochs to measure realistic traffic-correlation recall and staggered inter-transmission intervals (`Δt > 0`) where timing jitter and `timing_tolerance` meaningfully trade off.
3. **Traffic-Timing Topology Inference (`TTL` Causality):** Implement a bounded-delay TTL-decrement graph inference attacker on `B2`/`B3` `observer_events` to quantify residual topology leakage without neighbour-list disclosure.
4. **Traffic-Analysis Countermeasures & Sparse Topologies:** Evaluate randomized forwarding delays, dummy/cover transmissions, and sparse geometric BLE-like topologies (`20–30` seeds).
5. **Formal Literature Review & Hardware Prototype:** Complete verified academic literature comparison and evaluate synchronized BLE link-layer RPA + application-layer pseudonym rotation on physical BLE hardware.
