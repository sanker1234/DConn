# Research Problem, Objectives, and Scope

**Project Title:** Enhancing Privacy in Decentralized Bluetooth Mesh Communication Using Dynamic Identities
**Simulation Scope:** An abstract discrete-event simulation of a BLE-inspired decentralized mesh flooding protocol.

---

## 1. Background and Context

Decentralized wireless mesh networks enable peer-to-peer message propagation across multiple hops without relying on centralized servers or cellular infrastructure. In Bluetooth Low Energy (BLE)-inspired decentralized mesh architectures, devices rely on multi-hop flooding and periodic presence announcements to maintain reachability across intermediate relays.

DConn models this setting using an abstract discrete-event mesh flooding simulator that records per-neighbour forwarding events and presence announcements rather than physical BLE radio broadcast transmissions. Because metadata exposed in packet headers and presence payloads can be logged by a passive global observer, persistent device identifiers allow tracking across communication epochs, while explicit neighbour disclosures expose communication links between devices.

---

## 2. Problem Statement

In a decentralized flooding mesh where nodes use static application identifiers and publish 1-hop neighbour lists inside presence announcements:

1. **Cross-Epoch Identity Linkability:** Reusing static sender identifiers enables trivial tracking across epochs, and even when application identifiers rotate, structural traffic patterns (transmission counts, remaining hop-count sequences, and timing) can enable behavioural correlation.
2. **Topology Leakage via Announcements:** Including neighbour identifiers inside public announcements allows a passive observer to reconstruct the communication graph without participating actively in routing or compromising internal node state.

---

## 3. Research Gap Addressed by This Study

A complete privacy evaluation of decentralized mesh flooding requires separating what a passive observer can actually collect from evaluator ground truth (`identity_to_node`, receiver identities, and true edges), while systematically isolating the effects of identity rotation versus neighbour-list suppression across consistent topologies and seeds.

The current DConn simulation framework addresses this specific methodological need by implementing an isolated observer/evaluator architecture supporting controlled `B0–B3` comparisons across network scales (`10, 50, 100`) and reproducible seeds.

> **Literature Review Status:** This repository currently contains no verified external literature citations, bibliography, or comparative benchmarks against published BLE Mesh privacy papers. A formal literature review and verified bibliography must still be completed in the final academic report without fabricating references.

---

## 4. Research Question

> *To what extent can epoch-based dynamic application identities and restricted neighbour disclosure reduce direct identity linkability and explicit neighbour-list-based graph reconstruction in a BLE-inspired decentralized mesh network, while preserving simulated message-delivery performance, and what residual traffic-correlation risks remain?*

---

## 5. Research Objectives

### Main Research Objective
Design, implement, and evaluate a discrete-event privacy simulation framework for decentralized mesh flooding that isolates passive-observer knowledge from ground truth and measures the identity-linkability, topology-disclosure, and simulated flooding effects of epoch-based dynamic application identities and restricted neighbour disclosure.

### Specific Research Objectives
1. **Dynamic Application Identity Mechanism:** Derive deterministic, epoch-scoped cryptographic pseudonyms via HMAC-SHA256 (`src/dconn/identity.py`) so nodes avoid exposing persistent visible sender identifiers across epochs.
2. **Restricted Neighbour Disclosure Mechanism:** Implement domain-separated minimum-disclosure announcement tokens (`src/dconn/neighbour_policy.py`) that omit internal node IDs, application identifiers, and neighbour lists.
3. **Controlled `B0–B3` Experimental Evaluation:** Compare unprotected baseline (`B0`), dynamic identity only (`B1`), restricted disclosure only (`B2`), and combined protection (`B3`) on identical topologies and timing seeds (`src/dconn/experiments.py`).
4. **Residual Attack Assessment:** Quantify the effectiveness and limits of `B0–B3` against direct matching, exact traffic-fingerprint correlation, approximate traffic-fingerprint correlation (`src/dconn/correlation.py`), and explicit announcement-based graph reconstruction (`src/dconn/observer.py`).

---

## 6. Research Scope

- **In Scope:** Abstract `SimPy` discrete-event mesh flooding via per-neighbour forwarding events on undirected `NetworkX` graphs; epoch-based HMAC-SHA256 application pseudonyms; minimum-disclosure presence announcements; passive-observer sanitization; `direct`, `exact_traffic`, and `approximate_traffic` correlation attacks; `announcement_only` graph reconstruction; supplementary live-engine measurements of simulated delivery ratio, hop latency statistics, duplicate drops, and transmission counts.
- **Out of Scope:** Physical BLE RF channels (`37/38/39`), physical BLE broadcast radio semantics, PHY airtime and packet collisions, link-layer BLE MAC / Resolvable Private Addresses (RPAs) and RPA rotation, 31-byte BLE MTU/segmentation, BLE Mesh provisioning/IV Index/NetKey procedures, key exchange/distribution/re-keying, node mobility, dynamic packet loss, active/Byzantine attacks, and physical hardware experiments (detailed in [docs/limitations.md](limitations.md)).

---

## 7. Expected Contribution

1. A reproducible simulation engine (`src/dconn/`) and REST workbench (`src/dconn_api/`, `frontend/`, `dashboard/`) demonstrating strict separation between passive observer captures and evaluator ground truth.
2. Quantitative evidence clarifying both what epoch pseudonymization and announcement suppression accomplish (eliminating naive `direct` linkability and `announcement_only` topology leakage in the model) and what they fail to prevent (cross-epoch traffic-fingerprint correlation).
3. Explicit documentation of simulator constraints and methodological boundaries to guide future traffic-shaping defenses and physical-layer BLE evaluations.

---

## 8. Research Assumptions

1. **Per-Node Deterministic Simulation Secrets:** In `src/dconn/simulation.py`, `generate_simulation_secrets()` assigns each simulated node its own independent deterministic 256-bit secret (`sha256(f"DConn-simulation:{seed}:{node}")`), used solely for that node's pseudonym and announcement-token derivation under synchronized 64-bit unsigned `epoch` counters (`0 <= epoch < 2**64`). Peers do **not** share one common secret, and key exchange, distribution, synchronization, and re-keying are neither implemented nor evaluated.
2. **External Link-Layer Address Requirement:** BLE MAC and Resolvable Private Addresses (RPAs) are **not** represented in the simulator, and synchronized RPA rotation has neither been implemented nor tested. Link-layer address privacy is an external prerequisite for any future physical BLE deployment.
3. **Trusted Honest Nodes:** All nodes faithfully execute TTL forwarding, duplicate suppression, and privacy policies; no node is compromised or malicious.
4. **Static Undirected Connectivity:** Topology edges generated by `generate_mesh_topology` remain fixed and symmetric across all epochs within a run.
