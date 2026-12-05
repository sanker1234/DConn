# Threat Model and Security Boundaries

**Related Implementation:** [src/dconn/observer.py](../src/dconn/observer.py), [src/dconn/simulation.py](../src/dconn/simulation.py), [src/dconn/correlation.py](../src/dconn/correlation.py), [src/dconn_api/sanitizer.py](../src/dconn_api/sanitizer.py)

---

## 1. Adversary Model: Passive Global Observer

DConn models a **passive global observer** capable of monitoring all simulated per-neighbour forwarding events and periodic presence announcements across the mesh network across multiple discrete identity epochs (physical BLE broadcast radio semantics are not modeled). The observer operates strictly read-only: it records metadata without modifying, dropping, replaying, or injecting packets.

---

## 2. Observable vs. Unavailable Information

The simulator enforces strict data isolation in `simulate_privacy_scenario` ([src/dconn/simulation.py](../src/dconn/simulation.py)) and mirrors that boundary at the API layer via `ObserverSimulationResponse` and `ObserverIdentityInvestigationResponse` ([src/dconn_api/schemas.py](../src/dconn_api/schemas.py), `ConfigDict(extra="forbid")`).

### Information Observable by the Passive Observer
- **Visible Sender Identity (`sender`):** Either static `stable-node-{i}` (`B0`, `B2`) or 16-byte epoch-scoped HMAC pseudonym hex string (`B1`, `B3`).
- **Message Identifier (`message_id`):** Flood message identifier (uniform across nodes for a given flood).
- **Remaining Hop Count (`ttl`):** Remaining integer TTL carried in each per-neighbour forwarding event (`ttl >= 0`).
- **Transmission Timestamp (`time`):** Abstract discrete simulation clock value (`env.now`) when the forwarding event is logged.
- **Presence Announcements (`announcements`):**
  - In `B0` and `B1` (`restricted_disclosure_enabled=False`): `{"identity": visible_id, "neighbours": list[str], "epoch": epoch}`.
  - In `B2` and `B3` (`restricted_disclosure_enabled=True`): `create_announcement()` returns `{"announcement_id": str, "epoch": int, "protocol_version": 1}`; `simulate_privacy_scenario()` and API `ObserverAnnouncement` serialize `{"identity": announcement_id, "epoch": int, "protocol_version": 1, "announcement_id": announcement_id}` with `neighbours` omitted.

### Information Unavailable to the Passive Observer
- **Receiver Identity (`receiver`):** Omitted from `observer_events` and stripped from all Observer API models.
- **Ground-Truth Topology (`ground_truth_edges`):** Internal `nx.Graph` adjacency list.
- **Node Delivery Times (`delivery_times`, `delivered`):** Internal per-node delivery completion state.
- **Internal Identity-to-Node Mapping (`identity_to_node`):** Maps application identities (and in `B2`/`B3`, domain-separated `announcement_id` tokens) back to integer node indices `0..N-1`; retained solely for post-hoc evaluation.

---

## 3. Attacker Objectives

1. **Cross-Epoch Identity Correlation:** Link an observed sender identity in epoch $e$ to the corresponding physical/logical device's observed sender identity in epoch $e+1$.
2. **Neighbour-List-Based Graph Reconstruction:** Recover undirected communication edges $(u, v)$ connecting nodes in the mesh topology.
3. **Traffic-Fingerprint Correlation:** Exploit behavioural invariants (transmission count, ordered `ttl` sequence, timestamps, and inter-transmission intervals) to link rotating pseudonyms even when direct string identities change.

---

## 4. Implemented vs. Unimplemented Attacks

### Attacks Currently Implemented
1. **Direct Identity Matching (`correlate_direct_identities`):** Links `(id, id)` across consecutive epochs whenever the exact visible `sender` string persists.
2. **Exact Traffic Fingerprint Matching (`correlate_epochs`):** Groups each sender's epoch events into `(tx_count, tuple(ttl_sequence), tuple(rounded_6dp_timestamps))` and predicts `(prev_id, curr_id)` strictly when the signature occurs uniquely (1-to-1) in both epochs.
3. **Approximate Traffic Fingerprint Matching (`correlate_epochs_approximate`):** Discards absolute starting timestamps and matches `(tx_count, tuple(ttl_sequence), inter_tx_intervals)` where every corresponding interval differs by `<= timing_tolerance` (`0.45` default) and the match is mutually unique.
4. **Announcement-Based Graph Reconstruction (`observe_transmissions`):** Extracts undirected edges `tuple(sorted((identity, neighbour)))` exclusively from disclosed `announcement["neighbours"]` lists.

### Attacks Not Implemented
- **TTL-Causality / Timing-Based Graph Inference:** Inferring probable edges from `(u, ttl=k, t_u) -> (v, ttl=k-1, t_v ≈ t_u + delay)` inside `observer_events` when `neighbours` lists are withheld (`B2`/`B3`).
- **Multi-Message / Statistical Traffic Analysis:** Long-horizon flow correlation, degree-centrality graph alignment, or supervised/machine-learning clustering across varying workloads.
- **Graph-to-Identity Joining Beyond Announcements:** Combining recovered topology structure with forwarding patterns.

---

## 5. Trust Assumptions and Security Boundaries

- **Per-Node Secret Confidentiality:** Each simulated node receives its own deterministic secret (`node_secrets[node]` from `generate_simulation_secrets()`) used strictly to derive that node's pseudonyms and announcement tokens; secrets are assumed confidential to each node, while key exchange, distribution, synchronization, and re-keying are outside the simulator.
- **Domain Separation:** Application flooding (`b"DConn/application-identity/v1"`) and minimum-disclosure announcements (`b"DConn/announcement-identity/v1"`) use distinct HMAC domain tags, preventing an observer from linking an `announcement_id` token to a forwarding `sender` in `B2`/`B3`.
- **Link-Layer BLE Address Exclusion (External Requirement):** BLE MAC addresses and Resolvable Private Addresses (RPAs) are **not represented** by the simulator, and synchronized RPA rotation is neither implemented nor tested. Application-level pseudonym rotation in `src/dconn/identity.py` does not model or conceal lower-layer radio addresses; link-layer address privacy is an external requirement for any future physical BLE deployment.
- **Explicit Exclusions:** Active attacks (packet injection, replay, Sybil identities, wormholes, jamming, selective forwarding), compromised/Byzantine mesh nodes, side-channel key extraction, and physical RF direction-finding/RSSI localization are explicitly excluded from this threat model.
