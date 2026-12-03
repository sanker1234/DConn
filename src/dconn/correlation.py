
from dataclasses import dataclass
from math import isfinite


@dataclass
class CorrelationMetrics:
    """Evaluator-only metrics for identity-correlation predictions."""

    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1_score: float


def _extract_signatures(events: list[dict]) -> dict[str, tuple]:
    """
    Extract exact traffic fingerprints.

    Uses transmission count, TTL sequence and absolute timestamps.
    """

    if not isinstance(events, list):
        raise ValueError("Events must be provided as a list")

    grouped_events = {}

    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Each event must be a dictionary")

        if not {"sender", "time", "ttl"}.issubset(event):
            raise ValueError("Event is missing required fields")

        sender = event["sender"]
        timestamp = event["time"]
        ttl = event["ttl"]

        if not isinstance(sender, str) or not sender:
            raise ValueError("Invalid sender identity")

        if (
            not isinstance(timestamp, (int, float))
            or isinstance(timestamp, bool)
            or not isfinite(timestamp)
        ):
            raise ValueError("Invalid transmission timestamp")

        if not isinstance(ttl, int) or isinstance(ttl, bool) or ttl < 0:
            raise ValueError("TTL must be a non-negative integer")

        grouped_events.setdefault(sender, []).append(
            (round(float(timestamp), 6), ttl)
        )

    signatures = {}

    for identity, observations in grouped_events.items():
        ordered = sorted(observations)

        signatures[identity] = (
            len(ordered),
            tuple(ttl for timestamp, ttl in ordered),
            tuple(timestamp for timestamp, ttl in ordered),
        )

    return signatures


def correlate_direct_identities(
    previous_events: list[dict],
    current_events: list[dict],
) -> set[tuple[str, str]]:
    """Match identities that retain exactly the same visible identifier."""

    previous_signatures = _extract_signatures(previous_events)
    current_signatures = _extract_signatures(current_events)

    previous_ids = set(previous_signatures)
    current_ids = set(current_signatures)

    return {
        (identity, identity)
        for identity in previous_ids.intersection(current_ids)
    }


def correlate_epochs(
    previous_events: list[dict],
    current_events: list[dict],
) -> set[tuple[str, str]]:
    """
    Exact traffic-correlation attack.

    Matches transmission count, TTL sequence and absolute timestamps.
    Only unique fingerprints are accepted.
    """

    previous_signatures = _extract_signatures(previous_events)
    current_signatures = _extract_signatures(current_events)

    previous_index = {}
    current_index = {}

    for identity, signature in previous_signatures.items():
        previous_index.setdefault(signature, []).append(identity)

    for identity, signature in current_signatures.items():
        current_index.setdefault(signature, []).append(identity)

    predicted_links = set()

    for signature, previous_ids in previous_index.items():
        current_ids = current_index.get(signature, [])

        if len(previous_ids) == 1 and len(current_ids) == 1:
            predicted_links.add((previous_ids[0], current_ids[0]))

    return predicted_links


def correlate_epochs_approximate(
    previous_events: list[dict],
    current_events: list[dict],
    timing_tolerance: float = 0.45,
) -> set[tuple[str, str]]:
    """
    Approximate traffic-correlation attack.

    Uses:
    - Transmission count
    - TTL sequence
    - Inter-transmission intervals

    Absolute starting timestamps are ignored.

    A candidate matches when every corresponding inter-transmission
    interval differs by no more than timing_tolerance.

    Only mutually unique one-to-one matches are accepted.
    """

    if (
        not isinstance(timing_tolerance, (int, float))
        or isinstance(timing_tolerance, bool)
        or not isfinite(timing_tolerance)
        or timing_tolerance < 0
    ):
        raise ValueError("Timing tolerance must be finite and non-negative")

    previous_signatures = _extract_signatures(previous_events)
    current_signatures = _extract_signatures(current_events)

    def intervals(signature):
        timestamps = signature[2]

        return tuple(
            round(timestamps[i] - timestamps[i - 1], 6)
            for i in range(1, len(timestamps))
        )

    previous_intervals = {
        identity: intervals(signature)
        for identity, signature in previous_signatures.items()
    }

    current_intervals = {
        identity: intervals(signature)
        for identity, signature in current_signatures.items()
    }

    candidates = {}

    for previous_id, previous_signature in previous_signatures.items():
        previous_count, previous_ttls, _ = previous_signature
        previous_gaps = previous_intervals[previous_id]

        candidates[previous_id] = []

        for current_id, current_signature in current_signatures.items():
            current_count, current_ttls, _ = current_signature
            current_gaps = current_intervals[current_id]

            if previous_count != current_count:
                continue

            if previous_ttls != current_ttls:
                continue

            if len(previous_gaps) != len(current_gaps):
                continue

            matches_timing = all(
                abs(previous_gap - current_gap) <= timing_tolerance
                for previous_gap, current_gap in zip(
                    previous_gaps, current_gaps
                )
            )

            if matches_timing:
                candidates[previous_id].append(current_id)

    # Reverse index ensures that a current identity is also unique.
    reverse_candidates = {}

    for previous_id, current_ids in candidates.items():
        for current_id in current_ids:
            reverse_candidates.setdefault(current_id, []).append(previous_id)

    predicted_links = set()

    for previous_id, current_ids in candidates.items():
        if len(current_ids) != 1:
            continue

        current_id = current_ids[0]

        if len(reverse_candidates[current_id]) == 1:
            predicted_links.add((previous_id, current_id))

    return predicted_links


def evaluate_correlations(
    predicted_links: set[tuple[str, str]],
    previous_events: list[dict],
    current_events: list[dict],
    previous_identity_to_node: dict[str, int],
    current_identity_to_node: dict[str, int],
) -> CorrelationMetrics:
    """
    Evaluate predictions using evaluator-only ground truth.

    Identity mappings must never be passed to the attacker.
    """

    previous_signatures = _extract_signatures(previous_events)
    current_signatures = _extract_signatures(current_events)

    if not isinstance(predicted_links, set):
        raise ValueError("Predicted links must be a set")

    if not isinstance(previous_identity_to_node, dict):
        raise ValueError("Previous identity mapping must be a dictionary")

    if not isinstance(current_identity_to_node, dict):
        raise ValueError("Current identity mapping must be a dictionary")

    for link in predicted_links:
        if not isinstance(link, tuple) or len(link) != 2:
            raise ValueError("Each predicted link must be a pair")

        previous_id, current_id = link

        if previous_id not in previous_signatures:
            raise ValueError("Unknown previous observed identity")

        if current_id not in current_signatures:
            raise ValueError("Unknown current observed identity")

        if previous_id not in previous_identity_to_node:
            raise ValueError("Missing previous evaluator mapping")

        if current_id not in current_identity_to_node:
            raise ValueError("Missing current evaluator mapping")

    true_links = {
        (previous_id, current_id)
        for previous_id in previous_signatures
        for current_id in current_signatures
        if (
            previous_id in previous_identity_to_node
            and current_id in current_identity_to_node
            and previous_identity_to_node[previous_id]
            == current_identity_to_node[current_id]
        )
    }

    true_positives = len(predicted_links & true_links)
    false_positives = len(predicted_links - true_links)
    false_negatives = len(true_links - predicted_links)

    precision = (
        true_positives / (true_positives + false_positives)
        if true_positives + false_positives > 0
        else 0.0
    )

    recall = (
        true_positives / (true_positives + false_negatives)
        if true_positives + false_negatives > 0
        else 0.0
    )

    f1_score = (
        2 * precision * recall / (precision + recall)
        if precision + recall > 0
        else 0.0
    )

    return CorrelationMetrics(
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=false_negatives,
        precision=precision,
        recall=recall,
        f1_score=f1_score,
    )
