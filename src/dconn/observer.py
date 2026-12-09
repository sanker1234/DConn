
from dataclasses import dataclass, field
import math
from typing import Literal

from dconn.correlation import (
    _within_timing_tolerance,
    correlate_direct_identities,
    correlate_workload_epochs_approximate,
    extract_message_grouped_signatures,
)


@dataclass
class ObserverResult:
    """Information inferred by a passive network observer."""

    observed_identities: set[str] = field(default_factory=set)
    inferred_edges: set[tuple[str, str]] = field(default_factory=set)
    observed_transmissions: int = 0
    observed_announcements: int = 0


def observe_transmissions(
    transmissions: list[dict],
    announcements: list[dict] | None = None,
) -> ObserverResult:
    """
    Simulate a passive observer.

    The observer can see:
    - Transmitting application identity
    - Transmission timestamp and metadata
    - Presence announcements
    - Neighbour lists when they are disclosed

    The observer cannot access internal node IDs, the actual
    network graph, or the evaluator's identity mapping.
    """

    result = ObserverResult()

    # Process transmission observations.
    required_transmission_fields = {
        "sender",
        "time",
    }

    for event in transmissions:

        if not isinstance(event, dict):
            raise ValueError("Each transmission must be a dictionary")

        if not required_transmission_fields.issubset(event):
            raise ValueError("Transmission is missing required fields")

        sender = event["sender"]

        if sender is None:
            raise ValueError("Sender identity cannot be None")

        sender_id = str(sender)

        result.observed_identities.add(sender_id)
        result.observed_transmissions += 1

    # Process presence announcements.
    if announcements is None:
        announcements = []

    for announcement in announcements:

        if not isinstance(announcement, dict):
            raise ValueError("Each announcement must be a dictionary")

        if "identity" not in announcement:
            raise ValueError("Announcement is missing identity")

        identity = announcement["identity"]

        if not isinstance(identity, str) or not identity:
            raise ValueError("Invalid announcement identity")

        result.observed_identities.add(identity)
        result.observed_announcements += 1

        # Only disclosed neighbour lists reveal graph edges.
        neighbours = announcement.get("neighbours", [])

        if not isinstance(neighbours, list):
            raise ValueError("Neighbours must be a list")

        for neighbour in neighbours:

            if not isinstance(neighbour, str) or not neighbour:
                raise ValueError("Invalid neighbour identity")

            if neighbour == identity:
                continue

            result.observed_identities.add(neighbour)

            edge = tuple(sorted((identity, neighbour)))
            result.inferred_edges.add(edge)

    return result


TTLInferenceMode = Literal[
    "unique_candidate_only",
    "ambiguity_bounded",
    "all_candidates",
]

VALID_TTL_INFERENCE_MODES: tuple[TTLInferenceMode, ...] = (
    "unique_candidate_only",
    "ambiguity_bounded",
    "all_candidates",
)


@dataclass(frozen=True)
class TTLCandidateObservation:
    """
    Primary observer-side representation of causal parent ambiguity for one
    normalized forwarding event.

    All IDs are observer-visible sender identities (`visible_id`). Candidate
    parents indicate plausible upstream causal links within the configured TTL
    and timing bounds, NOT proven physical graph edges.
    """

    message_id: str
    child_identity: str
    child_ttl: int
    child_time: float
    candidate_parents: tuple[str, ...]


@dataclass(frozen=True)
class TTLCausalDiagnostics:
    """Observer-side ambiguity diagnostics across evaluated child events."""

    evaluated_child_events: int
    no_candidate_events: int
    unique_candidate_events: int
    ambiguous_events: int
    mean_candidate_set_size: float
    max_candidate_set_size: int
    unique_candidate_fraction: float


@dataclass
class TTLCausalInferenceResult:
    """
    Passive observer output for TTL-causality candidate topology inference.

    `candidate_edges` contains undirected visible-identity candidate causal links
    filtered by `mode`, NOT confirmed physical connections.
    """

    mode: TTLInferenceMode
    max_parent_candidates: int | None
    min_delay: float
    max_delay: float
    candidate_observations: list[TTLCandidateObservation] = field(default_factory=list)
    candidate_edges: set[tuple[str, str]] = field(default_factory=set)
    candidate_edge_support: dict[tuple[str, str], int] = field(default_factory=dict)
    candidate_edge_fractional_weight: dict[tuple[str, str], float] = field(default_factory=dict)
    diagnostics: TTLCausalDiagnostics = field(
        default_factory=lambda: TTLCausalDiagnostics(
            evaluated_child_events=0,
            no_candidate_events=0,
            unique_candidate_events=0,
            ambiguous_events=0,
            mean_candidate_set_size=0.0,
            max_candidate_set_size=0,
            unique_candidate_fraction=0.0,
        )
    )


def _resolve_ttl_delay_window(
    transmission_delay: float,
    timing_jitter: float,
    delay_padding: float,
    min_delay: float | None,
    max_delay: float | None,
) -> tuple[float, float]:
    """Validate and resolve the admissible single-hop causal delay bounds."""

    for name, val in (
        ("transmission_delay", transmission_delay),
        ("timing_jitter", timing_jitter),
        ("delay_padding", delay_padding),
    ):
        if (
            not isinstance(val, (int, float))
            or isinstance(val, bool)
            or not math.isfinite(val)
            or val < 0
        ):
            raise ValueError(f"{name} must be a non-negative finite number")

    if timing_jitter > transmission_delay:
        raise ValueError("timing_jitter cannot exceed transmission_delay")

    resolved_min = (
        max(0.0, float(transmission_delay) - float(timing_jitter) - float(delay_padding))
        if min_delay is None
        else float(min_delay)
    )
    resolved_max = (
        float(transmission_delay) + float(timing_jitter) + float(delay_padding)
        if max_delay is None
        else float(max_delay)
    )

    if (
        isinstance(min_delay, bool)
        or isinstance(max_delay, bool)
        or not math.isfinite(resolved_min)
        or not math.isfinite(resolved_max)
        or resolved_min < 0.0
        or resolved_max < resolved_min
    ):
        raise ValueError("Delay window must satisfy 0 <= min_delay <= max_delay")

    return round(resolved_min, 6), round(resolved_max, 6)


def infer_edges_ttl_causality(
    transmissions: list[dict],
    mode: TTLInferenceMode = "unique_candidate_only",
    max_parent_candidates: int | None = None,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    delay_padding: float = 0.0,
    min_delay: float | None = None,
    max_delay: float | None = None,
) -> TTLCausalInferenceResult:
    """
    Passive observer attack inferring candidate forwarding relationships solely
    from observable transmission metadata (`sender`, `message_id`, `ttl`, `time`).

    The observer never accesses `receiver`, `first_arrival_parent`,
    `first_arrival_tree_edges`, `ground_truth_edges`, or `identity_to_node`.

    Inference modes:
        - `"unique_candidate_only"`: emits candidate links only when `|P(v)| == 1`
          (uniquely attributed causal candidate transitions, not proven physical
          edges).
        - `"ambiguity_bounded"`: emits candidate links from observations with
          `1 <= |P(v)| <= max_parent_candidates`.
        - `"all_candidates"`: emits all pairs in every non-empty candidate set
          `P(v)`.

    Methodological limitations (causal ambiguity vs. physical topology):
        - Ambiguous candidate parents & dense BFS wavefronts: multiple nodes
          forwarding at the same TTL within `[min_delay, max_delay]` create
          `|P(v)| > 1`, so TTL/timing cannot distinguish true parents from
          concurrent siblings.
        - Multiple shortest paths: competing equal/near-equal paths place
          several nodes in `P(v)` while only the earliest triggers forwarding.
        - Duplicate suppression: redundant physical cross-edges dropped by
          receiver `seen` sets produce no downstream causal transitions.
        - Non-tree physical edges: same-level cross-edges (`ttl_u == ttl_v`)
          never exhibit unit TTL decrement for that flood.
        - Leaf nodes: degree-1 leaves and `ttl == 0` endpoints do not forward
          and emit zero child transmissions.
        - Multiple sources: varied roots diversify observed paths but do not
          guarantee physical edge recovery across repeated central hubs.
        - Overlapping messages: grouping strictly by `message_id` prevents
          cross-message causal pairing, assuming `message_id` remains observable.
        - Timing jitter: non-zero jitter widens `[delay - jitter, delay + jitter]`,
          increasing potential false-positive overlap while sometimes splitting
          synchronized waves; misspecified windows drop true causal hops.
    """

    if not isinstance(transmissions, list):
        raise ValueError("transmissions must be provided as a list")

    if mode not in VALID_TTL_INFERENCE_MODES:
        raise ValueError(f"mode must be one of {VALID_TTL_INFERENCE_MODES}")

    if mode == "unique_candidate_only":
        if max_parent_candidates is not None and (
            not isinstance(max_parent_candidates, int)
            or isinstance(max_parent_candidates, bool)
            or max_parent_candidates != 1
        ):
            raise ValueError("unique_candidate_only requires max_parent_candidates == 1")
        resolved_cap: int | None = 1
    elif mode == "ambiguity_bounded":
        resolved_cap = 2 if max_parent_candidates is None else max_parent_candidates
        if (
            not isinstance(resolved_cap, int)
            or isinstance(resolved_cap, bool)
            or resolved_cap < 1
        ):
            raise ValueError("ambiguity_bounded requires max_parent_candidates >= 1")
    else:
        if max_parent_candidates is not None:
            raise ValueError("all_candidates does not accept max_parent_candidates")
        resolved_cap = None

    resolved_min, resolved_max = _resolve_ttl_delay_window(
        transmission_delay=transmission_delay,
        timing_jitter=timing_jitter,
        delay_padding=delay_padding,
        min_delay=min_delay,
        max_delay=max_delay,
    )

    required_fields = {"sender", "message_id", "ttl", "time"}
    # Deduplicate sibling per-neighbour transmissions per (message_id, sender, ttl).
    by_message: dict[str, dict[tuple[str, int], float]] = {}

    for event in transmissions:
        if not isinstance(event, dict):
            raise ValueError("Each transmission must be a dictionary")
        if not required_fields.issubset(event):
            raise ValueError("Transmission is missing required fields")

        sender = event["sender"]
        message_id = event["message_id"]
        ttl = event["ttl"]
        timestamp = event["time"]

        if not isinstance(sender, str) or not sender:
            raise ValueError("Invalid sender identity")
        if not isinstance(message_id, str) or not message_id:
            raise ValueError("Invalid message_id")
        if not isinstance(ttl, int) or isinstance(ttl, bool) or ttl < 0:
            raise ValueError("TTL must be a non-negative integer")
        if (
            not isinstance(timestamp, (int, float))
            or isinstance(timestamp, bool)
            or not math.isfinite(timestamp)
        ):
            raise ValueError("Invalid transmission timestamp")

        rounded_time = round(float(timestamp), 6)
        msg_nodes = by_message.setdefault(message_id, {})
        key = (sender, ttl)
        if key not in msg_nodes or rounded_time < msg_nodes[key]:
            msg_nodes[key] = rounded_time

    candidate_observations: list[TTLCandidateObservation] = []
    candidate_edges: set[tuple[str, str]] = set()
    candidate_edge_support: dict[tuple[str, str], int] = {}
    candidate_edge_fractional_weight: dict[tuple[str, str], float] = {}

    no_candidate_events = 0
    unique_candidate_events = 0
    ambiguous_events = 0
    total_candidates = 0
    max_candidates = 0

    for message_id in sorted(by_message):
        msg_events = by_message[message_id]
        by_ttl: dict[int, list[tuple[str, float]]] = {}
        for (sender, ttl), t_tx in msg_events.items():
            by_ttl.setdefault(ttl, []).append((sender, t_tx))

        sorted_events = sorted(
            ((t_tx, ttl, sender) for (sender, ttl), t_tx in msg_events.items()),
            key=lambda item: (item[0], -item[1], item[2]),
        )

        for child_time, child_ttl, child_id in sorted_events:
            upstream_nodes = by_ttl.get(child_ttl + 1, [])
            parents = sorted(
                {
                    parent_id
                    for parent_id, parent_time in upstream_nodes
                    if parent_id != child_id
                    and resolved_min <= round(child_time - parent_time, 6) <= resolved_max
                }
            )
            parent_count = len(parents)

            candidate_observations.append(
                TTLCandidateObservation(
                    message_id=message_id,
                    child_identity=child_id,
                    child_ttl=child_ttl,
                    child_time=child_time,
                    candidate_parents=tuple(parents),
                )
            )

            total_candidates += parent_count
            if parent_count > max_candidates:
                max_candidates = parent_count

            if parent_count == 0:
                no_candidate_events += 1
            elif parent_count == 1:
                unique_candidate_events += 1
            else:
                ambiguous_events += 1

            if parent_count > 0 and (resolved_cap is None or parent_count <= resolved_cap):
                weight = 1.0 / parent_count
                for parent_id in parents:
                    edge = tuple(sorted((parent_id, child_id)))
                    candidate_edges.add(edge)
                    candidate_edge_support[edge] = candidate_edge_support.get(edge, 0) + 1
                    candidate_edge_fractional_weight[edge] = (
                        candidate_edge_fractional_weight.get(edge, 0.0) + weight
                    )

    evaluated_child_events = len(candidate_observations)
    diagnostics = TTLCausalDiagnostics(
        evaluated_child_events=evaluated_child_events,
        no_candidate_events=no_candidate_events,
        unique_candidate_events=unique_candidate_events,
        ambiguous_events=ambiguous_events,
        mean_candidate_set_size=(
            total_candidates / evaluated_child_events if evaluated_child_events > 0 else 0.0
        ),
        max_candidate_set_size=max_candidates,
        unique_candidate_fraction=(
            unique_candidate_events / evaluated_child_events
            if evaluated_child_events > 0
            else 0.0
        ),
    )

    return TTLCausalInferenceResult(
        mode=mode,
        max_parent_candidates=resolved_cap,
        min_delay=resolved_min,
        max_delay=resolved_max,
        candidate_observations=candidate_observations,
        candidate_edges=candidate_edges,
        candidate_edge_support=candidate_edge_support,
        candidate_edge_fractional_weight=candidate_edge_fractional_weight,
        diagnostics=diagnostics,
    )


# ---------------------------------------------------------------------------
# Stage 6 Additive Multi-Epoch Observer Linkage & TTL Evidence Pooling
# ---------------------------------------------------------------------------

CrossEpochLinkageMethod = Literal["direct", "approximate_message_aware"]
VALID_LINKAGE_METHODS: tuple[CrossEpochLinkageMethod, ...] = (
    "direct",
    "approximate_message_aware",
)


@dataclass(frozen=True)
class ConflictingLinkRecord:
    """Pairwise cross-epoch link rejected because merging violates single-ID-per-epoch chain invariants."""

    previous_epoch: int
    previous_identity: str
    current_epoch: int
    current_identity: str
    reason: str


@dataclass(frozen=True)
class TransitionLinkageStats:
    """Observer-only summary for one consecutive epoch transition."""

    previous_epoch: int
    current_epoch: int
    previous_observed_identities: int
    current_observed_identities: int
    linked_count: int
    unlinked_count: int
    ambiguous_count: int
    linkage_coverage: float | None
    abstention_rate: float | None


@dataclass(frozen=True)
class ObserverChain:
    """Observer-only multi-epoch identity chain (at most one visible_id per epoch)."""

    chain_id: str
    epoch_identities: dict[int, str | None]

    @property
    def active_epochs(self) -> tuple[int, ...]:
        return tuple(ep for ep, ident in self.epoch_identities.items() if ident is not None)


@dataclass(frozen=True)
class CrossEpochLinkageResult:
    """Complete observer-side multi-epoch chain reconstruction without evaluator ground truth."""

    linkage_method: CrossEpochLinkageMethod
    epochs: tuple[int, ...]
    timing_tolerance: float | None
    chains: tuple[ObserverChain, ...]
    identity_to_chain: dict[tuple[int, str], str]
    accepted_links: tuple[tuple[int, str, int, str], ...]
    conflicting_links: tuple[ConflictingLinkRecord, ...]
    transition_stats: tuple[TransitionLinkageStats, ...]
    linked_identities: int
    unlinked_identities: int
    ambiguous_identities: int
    linkage_coverage: float | None
    abstention_rate: float | None
    chain_count: int


@dataclass(frozen=True)
class NormalizedTTLCandidateEvidence:
    """Preserved per-observation causal candidate evidence anchored to observer chains."""

    epoch: int
    message_id: str
    child_identity: str
    candidate_parent_identity: str
    child_ttl: int
    child_time: float
    candidate_set_size: int
    observation_fractional_weight: float
    within_epoch_edge_support: int
    within_epoch_fractional_weight: float
    chain_edge: tuple[str, str]


@dataclass(frozen=True)
class PooledCandidateEdgeEvidence:
    """
    Aggregated multi-epoch causal evidence for one observer chain pair.

    Explicitly separates within-epoch message multiplicity (`message_support`,
    `fractional_weight_sum`) from cross-epoch persistence (`epoch_support`,
    `distinct_epoch_fractional_weight`). Fractional weights remain deterministic
    allocations (1 / |P(v)|), never statistical probabilities.
    """

    chain_edge: tuple[str, str]
    message_support: int
    epoch_support: int
    observed_epochs: tuple[int, ...]
    fractional_weight_sum: float
    distinct_epoch_fractional_weight: float
    mean_candidate_set_size: float


@dataclass
class MultiEpochTTLPoolingResult:
    """Strict passive-observer multi-epoch TTL-causality topology inference result."""

    epochs: tuple[int, ...]
    linkage: CrossEpochLinkageResult
    mode: TTLInferenceMode
    max_parent_candidates: int | None
    min_delay: float
    max_delay: float
    min_epoch_support: int
    per_epoch_results: dict[int, TTLCausalInferenceResult]
    normalized_evidence: tuple[NormalizedTTLCandidateEvidence, ...]
    pooled_edge_evidence: dict[tuple[str, str], PooledCandidateEdgeEvidence]
    candidate_chain_edges: set[tuple[str, str]]
    mean_candidate_set_size: float
    unique_candidate_fraction: float
    mean_epoch_support: float | None
    mean_fractional_weight_sum: float | None
    mean_distinct_epoch_fractional_weight: float | None


def _count_approximate_ambiguous_identities(
    previous_events: list[dict],
    current_events: list[dict],
    timing_tolerance: float,
) -> tuple[int, int, int]:
    """Count (previous_observed, ambiguous_prev, zero_candidate_prev) using observer events only."""
    prev_sigs = extract_message_grouped_signatures(previous_events)
    curr_sigs = extract_message_grouped_signatures(current_events)

    forward: dict[str, list[str]] = {}
    for prev_id, prev_sig in prev_sigs.items():
        matches: list[str] = []
        for curr_id, curr_sig in curr_sigs.items():
            if prev_sig.burst_signatures != curr_sig.burst_signatures:
                continue
            if len(prev_sig.onset_intervals) != len(curr_sig.onset_intervals):
                continue
            if not all(
                _within_timing_tolerance(pg, cg, timing_tolerance)
                for pg, cg in zip(prev_sig.onset_intervals, curr_sig.onset_intervals)
            ):
                continue
            if all(
                len(pi) == len(ci)
                and all(_within_timing_tolerance(p, c, timing_tolerance) for p, c in zip(pi, ci))
                for pi, ci in zip(prev_sig.inner_intervals, curr_sig.inner_intervals)
            ):
                matches.append(curr_id)
        forward[prev_id] = matches

    reverse_counts: dict[str, int] = {}
    for c_list in forward.values():
        for cid in c_list:
            reverse_counts[cid] = reverse_counts.get(cid, 0) + 1

    ambiguous = 0
    zero_cand = 0
    for prev_id, c_list in forward.items():
        if len(c_list) == 0:
            zero_cand += 1
        elif len(c_list) > 1 or reverse_counts.get(c_list[0], 0) > 1:
            ambiguous += 1

    return len(prev_sigs), ambiguous, zero_cand


def build_observer_chains(
    epoch_events: list[tuple[int, list[dict]]],
    *,
    linkage_method: CrossEpochLinkageMethod = "direct",
    timing_tolerance: float = 0.45,
    extra_pairwise_links: tuple[tuple[int, str, int, str], ...] = (),
) -> CrossEpochLinkageResult:
    """
    Construct deterministic observer-only multi-epoch chains across ordered epochs.

    Guarantees:
    - Each chain holds at most one visible identity per epoch.
    - Each observed ``(epoch, visible_id)`` belongs to exactly one chain.
    - Conflicting pairwise links (overlapping epochs) never silently merge chains.
    - Missing epochs are represented explicitly as ``None``.
    """
    if not epoch_events:
        raise ValueError("epoch_events must contain at least one epoch")
    if linkage_method not in VALID_LINKAGE_METHODS:
        raise ValueError(f"linkage_method must be one of {VALID_LINKAGE_METHODS}")
    if (
        not isinstance(timing_tolerance, (int, float))
        or isinstance(timing_tolerance, bool)
        or not math.isfinite(timing_tolerance)
        or timing_tolerance < 0
    ):
        raise ValueError("timing_tolerance must be finite and non-negative")

    ordered_epochs_pairs = sorted(epoch_events, key=lambda pair: int(pair[0]))
    epochs = tuple(int(ep) for ep, _ in ordered_epochs_pairs)
    if len(set(epochs)) != len(epochs):
        raise ValueError("Duplicate epoch numbers are not permitted")

    events_by_epoch: dict[int, list[dict]] = {int(ep): list(ev) for ep, ev in ordered_epochs_pairs}

    # Discover all observed sender identities strictly from sanitized events.
    observed_by_epoch: dict[int, set[str]] = {}
    for ep in epochs:
        obs = observe_transmissions(events_by_epoch[ep], announcements=None)
        observed_by_epoch[ep] = {
            str(e["sender"]) for e in events_by_epoch[ep] if isinstance(e, dict) and e.get("sender")
        } & obs.observed_identities

    # Initialize singleton equivalence groups keyed by internal temporary group ID.
    groups: dict[int, dict[int, str]] = {}
    node_owner: dict[tuple[int, str], int] = {}
    next_gid = 0
    for ep in epochs:
        for vis_id in sorted(observed_by_epoch[ep]):
            groups[next_gid] = {ep: vis_id}
            node_owner[(ep, vis_id)] = next_gid
            next_gid += 1

    pairwise_candidates: list[tuple[int, str, int, str]] = []
    transition_stats: list[TransitionLinkageStats] = []

    for idx in range(len(epochs) - 1):
        prev_ep = epochs[idx]
        curr_ep = epochs[idx + 1]
        prev_ev = events_by_epoch[prev_ep]
        curr_ev = events_by_epoch[curr_ep]

        prev_count = len(observed_by_epoch[prev_ep])
        curr_count = len(observed_by_epoch[curr_ep])

        if linkage_method == "direct":
            links = correlate_direct_identities(prev_ev, curr_ev)
            ambiguous_count = 0
        else:
            links = correlate_workload_epochs_approximate(
                prev_ev,
                curr_ev,
                timing_tolerance=float(timing_tolerance),
            )
            _, ambiguous_count, _ = _count_approximate_ambiguous_identities(
                prev_ev,
                curr_ev,
                float(timing_tolerance),
            )

        linked_count = len(links)
        unlinked_count = max(0, prev_count - linked_count)
        cov = (linked_count / prev_count) if prev_count > 0 else None
        abst = (1.0 - cov) if cov is not None else None
        transition_stats.append(
            TransitionLinkageStats(
                previous_epoch=prev_ep,
                current_epoch=curr_ep,
                previous_observed_identities=prev_count,
                current_observed_identities=curr_count,
                linked_count=linked_count,
                unlinked_count=unlinked_count,
                ambiguous_count=ambiguous_count,
                linkage_coverage=cov,
                abstention_rate=abst,
            )
        )
        for p_id, c_id in sorted(links):
            pairwise_candidates.append((prev_ep, p_id, curr_ep, c_id))

    for p_ep, p_id, c_ep, c_id in extra_pairwise_links:
        pairwise_candidates.append((int(p_ep), str(p_id), int(c_ep), str(c_id)))

    accepted_links: list[tuple[int, str, int, str]] = []
    conflicts: list[ConflictingLinkRecord] = []

    for prev_ep, prev_id, curr_ep, curr_id in pairwise_candidates:
        if prev_ep == curr_ep:
            conflicts.append(
                ConflictingLinkRecord(
                    previous_epoch=prev_ep,
                    previous_identity=prev_id,
                    current_epoch=curr_ep,
                    current_identity=curr_id,
                    reason="same_epoch_link_forbidden",
                )
            )
            continue
        k_prev = (prev_ep, prev_id)
        k_curr = (curr_ep, curr_id)
        if k_prev not in node_owner or k_curr not in node_owner:
            conflicts.append(
                ConflictingLinkRecord(
                    previous_epoch=prev_ep,
                    previous_identity=prev_id,
                    current_epoch=curr_ep,
                    current_identity=curr_id,
                    reason="unknown_observed_identity",
                )
            )
            continue

        gid_u = node_owner[k_prev]
        gid_v = node_owner[k_curr]
        if gid_u == gid_v:
            accepted_links.append((prev_ep, prev_id, curr_ep, curr_id))
            continue

        members_u = groups[gid_u]
        members_v = groups[gid_v]
        overlap = set(members_u.keys()) & set(members_v.keys())
        if overlap:
            conflicts.append(
                ConflictingLinkRecord(
                    previous_epoch=prev_ep,
                    previous_identity=prev_id,
                    current_epoch=curr_ep,
                    current_identity=curr_id,
                    reason=f"epoch_overlap_conflict:{sorted(overlap)}",
                )
            )
            continue

        # Merge gid_v into gid_u safely while disjoint.
        merged = dict(members_u)
        merged.update(members_v)
        groups[gid_u] = merged
        for ep_m, id_m in members_v.items():
            node_owner[(ep_m, id_m)] = gid_u
        del groups[gid_v]
        accepted_links.append((prev_ep, prev_id, curr_ep, curr_id))

    sorted_groups = sorted(
        groups.values(),
        key=lambda g: (
            min(g.keys()),
            tuple((ep, g[ep]) for ep in sorted(g.keys())),
        ),
    )

    chains: list[ObserverChain] = []
    identity_to_chain: dict[tuple[int, str], str] = {}
    for idx, member_map in enumerate(sorted_groups):
        chain_id = f"chain-{idx:04d}"
        full_map: dict[int, str | None] = {ep: member_map.get(ep) for ep in epochs}
        chains.append(ObserverChain(chain_id=chain_id, epoch_identities=full_map))
        for ep, vis_id in member_map.items():
            identity_to_chain[(ep, vis_id)] = chain_id

    total_prev = sum(st.previous_observed_identities for st in transition_stats)
    total_linked = sum(st.linked_count for st in transition_stats)
    total_unlinked = sum(st.unlinked_count for st in transition_stats)
    total_ambiguous = sum(st.ambiguous_count for st in transition_stats)
    agg_cov = (total_linked / total_prev) if total_prev > 0 else None
    agg_abst = (1.0 - agg_cov) if agg_cov is not None else None

    return CrossEpochLinkageResult(
        linkage_method=linkage_method,
        epochs=epochs,
        timing_tolerance=float(timing_tolerance) if linkage_method == "approximate_message_aware" else None,
        chains=tuple(chains),
        identity_to_chain=identity_to_chain,
        accepted_links=tuple(accepted_links),
        conflicting_links=tuple(conflicts),
        transition_stats=tuple(transition_stats),
        linked_identities=total_linked,
        unlinked_identities=total_unlinked,
        ambiguous_identities=total_ambiguous,
        linkage_coverage=agg_cov,
        abstention_rate=agg_abst,
        chain_count=len(chains),
    )


def normalize_ttl_candidate_evidence(
    *,
    epoch: int,
    ttl_result: TTLCausalInferenceResult,
    identity_to_chain: dict[tuple[int, str], str],
    resolved_cap: int | None,
) -> list[NormalizedTTLCandidateEvidence]:
    """
    Normalize qualifying per-epoch TTL observations onto resolved observer chains
    while preserving original message IDs, candidate-set sizes, and deterministic
    fractional weights (1 / |P(v)|).
    """
    normalized: list[NormalizedTTLCandidateEvidence] = []
    seen_dedup: set[tuple[int, str, str, str, int]] = set()

    for obs in ttl_result.candidate_observations:
        parent_count = len(obs.candidate_parents)
        if parent_count == 0 or (resolved_cap is not None and parent_count > resolved_cap):
            continue

        obs_weight = 1.0 / parent_count
        child_chain = identity_to_chain[(epoch, obs.child_identity)]

        for parent_id in obs.candidate_parents:
            dedup_key = (epoch, obs.message_id, obs.child_identity, parent_id, obs.child_ttl)
            if dedup_key in seen_dedup:
                continue
            seen_dedup.add(dedup_key)

            id_edge = tuple(sorted((parent_id, obs.child_identity)))
            parent_chain = identity_to_chain[(epoch, parent_id)]
            if parent_chain == child_chain:
                continue
            chain_edge = tuple(sorted((parent_chain, child_chain)))

            normalized.append(
                NormalizedTTLCandidateEvidence(
                    epoch=epoch,
                    message_id=obs.message_id,
                    child_identity=obs.child_identity,
                    candidate_parent_identity=parent_id,
                    child_ttl=obs.child_ttl,
                    child_time=obs.child_time,
                    candidate_set_size=parent_count,
                    observation_fractional_weight=obs_weight,
                    within_epoch_edge_support=ttl_result.candidate_edge_support.get(id_edge, 0),
                    within_epoch_fractional_weight=ttl_result.candidate_edge_fractional_weight.get(id_edge, 0.0),
                    chain_edge=chain_edge,
                )
            )

    return normalized


def pool_ttl_causality_across_epochs(
    epoch_events: list[tuple[int, list[dict]]],
    *,
    linkage_method: CrossEpochLinkageMethod = "approximate_message_aware",
    timing_tolerance: float = 0.45,
    mode: TTLInferenceMode = "unique_candidate_only",
    max_parent_candidates: int | None = None,
    transmission_delay: float = 1.0,
    timing_jitter: float = 0.0,
    delay_padding: float = 0.0,
    min_delay: float | None = None,
    max_delay: float | None = None,
    min_epoch_support: int = 1,
    extra_pairwise_links: tuple[tuple[int, str, int, str], ...] = (),
) -> MultiEpochTTLPoolingResult:
    """
    Passive observer multi-epoch TTL-causality topology inference & evidence pooling.

    Strictly operates on sanitized ``(epoch, observer_events)`` streams only:
    never accesses ``identity_to_node``, secrets, ``receiver``, or physical edges.
    """
    if not isinstance(min_epoch_support, int) or isinstance(min_epoch_support, bool) or min_epoch_support < 1:
        raise ValueError("min_epoch_support must be a positive integer >= 1")

    linkage = build_observer_chains(
        epoch_events,
        linkage_method=linkage_method,
        timing_tolerance=timing_tolerance,
        extra_pairwise_links=extra_pairwise_links,
    )

    events_by_epoch = {int(ep): list(ev) for ep, ev in epoch_events}
    per_epoch_results: dict[int, TTLCausalInferenceResult] = {}
    all_normalized: list[NormalizedTTLCandidateEvidence] = []

    resolved_cap: int | None = (
        1 if mode == "unique_candidate_only"
        else (None if mode == "all_candidates" else (2 if max_parent_candidates is None else max_parent_candidates))
    )

    total_evaluated = 0
    total_unique = 0
    weighted_cand_sum = 0.0

    for ep in linkage.epochs:
        ttl_res = infer_edges_ttl_causality(
            events_by_epoch[ep],
            mode=mode,
            max_parent_candidates=max_parent_candidates,
            transmission_delay=transmission_delay,
            timing_jitter=timing_jitter,
            delay_padding=delay_padding,
            min_delay=min_delay,
            max_delay=max_delay,
        )
        per_epoch_results[ep] = ttl_res
        ev_cnt = ttl_res.diagnostics.evaluated_child_events
        total_evaluated += ev_cnt
        total_unique += ttl_res.diagnostics.unique_candidate_events
        weighted_cand_sum += ttl_res.diagnostics.mean_candidate_set_size * ev_cnt

        all_normalized.extend(
            normalize_ttl_candidate_evidence(
                epoch=ep,
                ttl_result=ttl_res,
                identity_to_chain=linkage.identity_to_chain,
                resolved_cap=ttl_res.max_parent_candidates if mode != "all_candidates" else None,
            )
        )

    grouped: dict[tuple[str, str], list[NormalizedTTLCandidateEvidence]] = {}
    for ev in all_normalized:
        grouped.setdefault(ev.chain_edge, []).append(ev)

    pooled_edge_evidence: dict[tuple[str, str], PooledCandidateEdgeEvidence] = {}
    candidate_chain_edges: set[tuple[str, str]] = set()

    for chain_edge in sorted(grouped):
        ev_list = grouped[chain_edge]
        distinct_eps = tuple(sorted({ev.epoch for ev in ev_list}))
        epoch_support = len(distinct_eps)
        msg_support = len(ev_list)
        frac_sum = sum(ev.observation_fractional_weight for ev in ev_list)
        # Distinct-epoch fractional weight sums at most 1.0 per distinct epoch (max per-obs allocation in that epoch).
        distinct_frac = sum(
            max(ev.observation_fractional_weight for ev in ev_list if ev.epoch == ep)
            for ep in distinct_eps
        )
        mean_pset = sum(ev.candidate_set_size for ev in ev_list) / msg_support

        pooled_ev = PooledCandidateEdgeEvidence(
            chain_edge=chain_edge,
            message_support=msg_support,
            epoch_support=epoch_support,
            observed_epochs=distinct_eps,
            fractional_weight_sum=frac_sum,
            distinct_epoch_fractional_weight=distinct_frac,
            mean_candidate_set_size=mean_pset,
        )
        pooled_edge_evidence[chain_edge] = pooled_ev
        if epoch_support >= min_epoch_support:
            candidate_chain_edges.add(chain_edge)

    emitted_records = [pooled_edge_evidence[e] for e in sorted(candidate_chain_edges)]
    mean_epoch_sup = (
        sum(r.epoch_support for r in emitted_records) / len(emitted_records)
        if emitted_records
        else None
    )
    mean_frac_sum = (
        sum(r.fractional_weight_sum for r in emitted_records) / len(emitted_records)
        if emitted_records
        else None
    )
    mean_distinct_frac = (
        sum(r.distinct_epoch_fractional_weight for r in emitted_records) / len(emitted_records)
        if emitted_records
        else None
    )

    first_res = per_epoch_results[linkage.epochs[0]]
    return MultiEpochTTLPoolingResult(
        epochs=linkage.epochs,
        linkage=linkage,
        mode=mode,
        max_parent_candidates=resolved_cap if mode == "ambiguity_bounded" else first_res.max_parent_candidates,
        min_delay=first_res.min_delay,
        max_delay=first_res.max_delay,
        min_epoch_support=min_epoch_support,
        per_epoch_results=per_epoch_results,
        normalized_evidence=tuple(all_normalized),
        pooled_edge_evidence=pooled_edge_evidence,
        candidate_chain_edges=candidate_chain_edges,
        mean_candidate_set_size=(weighted_cand_sum / total_evaluated if total_evaluated > 0 else 0.0),
        unique_candidate_fraction=(total_unique / total_evaluated if total_evaluated > 0 else 0.0),
        mean_epoch_support=mean_epoch_sup,
        mean_fractional_weight_sum=mean_frac_sum,
        mean_distinct_epoch_fractional_weight=mean_distinct_frac,
    )
