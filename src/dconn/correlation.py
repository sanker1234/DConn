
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


def _validate_correlation_events(
    events: list[dict],
    require_message_id: bool = False,
) -> list[tuple[str, float, int, str | None]]:
    """Validate observer event dicts and normalize timestamp/TTL records."""

    if not isinstance(events, list):
        raise ValueError("Events must be provided as a list")

    required_fields = {"sender", "time", "ttl"}
    if require_message_id:
        required_fields.add("message_id")

    normalized: list[tuple[str, float, int, str | None]] = []

    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Each event must be a dictionary")

        if not required_fields.issubset(event):
            raise ValueError("Event is missing required fields")

        sender = event["sender"]
        timestamp = event["time"]
        ttl = event["ttl"]
        message_id = event.get("message_id")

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

        if require_message_id and (not isinstance(message_id, str) or not message_id):
            raise ValueError("Invalid message_id")

        normalized.append((sender, round(float(timestamp), 6), ttl, message_id))

    return normalized


def compute_non_zero_interval_fraction(events: list[dict]) -> float:
    """
    Compute the sender-level fraction of observed senders exhibiting timing spread.

    Numerator:
        Count of distinct observed `sender` identities in `events` that have at
        least one strictly positive consecutive inter-transmission timestamp
        interval (`round(t[i] - t[i - 1], 6) > 0.0`).
    Denominator:
        Total count of distinct observed `sender` identities in `events`
        (`len(grouped_times)`).

    Note:
        This is a sender-level fraction, NOT the fraction of individual
        inter-transmission intervals (`non_zero_intervals / total_intervals`).
    """

    normalized = _validate_correlation_events(events, require_message_id=False)
    if not normalized:
        return 0.0

    grouped_times: dict[str, list[float]] = {}
    for sender, timestamp, _, _ in normalized:
        grouped_times.setdefault(sender, []).append(timestamp)

    non_zero_count = 0
    for timestamps in grouped_times.values():
        ordered = sorted(timestamps)
        if any(
            round(ordered[idx] - ordered[idx - 1], 6) > 0.0
            for idx in range(1, len(ordered))
        ):
            non_zero_count += 1

    return non_zero_count / len(grouped_times)


@dataclass(frozen=True)
class MessageGroupedSignature:
    """Message-scoped traffic signature preventing cross-message interleaving."""

    burst_signatures: tuple[tuple[int, tuple[int, ...]], ...]
    per_burst_timestamps: tuple[tuple[float, ...], ...]
    onset_times: tuple[float, ...]
    onset_intervals: tuple[float, ...]
    inner_intervals: tuple[tuple[float, ...], ...]


def extract_message_grouped_signatures(
    events: list[dict],
) -> dict[str, MessageGroupedSignature]:
    """
    Extract message-scoped traffic signatures per sender.

    Events are first grouped by `(sender, message_id)` so unrelated concurrent
    messages do not interleave into one flattened TTL sequence. Bursts are then
    sorted chronologically by earliest onset timestamp (`timestamps[0]`) and the
    epoch-local `message_id` labels are discarded.

    Note:
        Downstream correlation aligns resulting bursts positionally by
        chronological index across epochs (`k`-th burst vs. `k`-th burst). This
        positional matching does NOT prove that aligned bursts represent the
        same original message; under varying source schedules or swapped
        overlapping onset order, unrelated bursts may align accidentally.
    """

    normalized = _validate_correlation_events(events, require_message_id=True)
    grouped_by_msg: dict[str, dict[str, list[tuple[float, int]]]] = {}

    for sender, timestamp, ttl, message_id in normalized:
        grouped_by_msg.setdefault(sender, {}).setdefault(str(message_id), []).append(
            (timestamp, ttl)
        )

    signatures: dict[str, MessageGroupedSignature] = {}

    for identity, msg_map in grouped_by_msg.items():
        bursts: list[
            tuple[
                float,
                tuple[int, tuple[int, ...]],
                tuple[float, ...],
                tuple[float, ...],
            ]
        ] = []

        for observations in msg_map.values():
            ordered = sorted(observations)
            timestamps = tuple(t for t, _ in ordered)
            ttls = tuple(ttl for _, ttl in ordered)
            burst_sig = (len(ordered), ttls)
            inner_gaps = tuple(
                round(timestamps[i] - timestamps[i - 1], 6)
                for i in range(1, len(timestamps))
            )
            bursts.append((timestamps[0], burst_sig, timestamps, inner_gaps))

        bursts.sort(key=lambda entry: (entry[0], entry[1], entry[2]))

        onset_times = tuple(entry[0] for entry in bursts)
        onset_intervals = tuple(
            round(onset_times[i] - onset_times[i - 1], 6)
            for i in range(1, len(onset_times))
        )

        signatures[identity] = MessageGroupedSignature(
            burst_signatures=tuple(entry[1] for entry in bursts),
            per_burst_timestamps=tuple(entry[2] for entry in bursts),
            onset_times=onset_times,
            onset_intervals=onset_intervals,
            inner_intervals=tuple(entry[3] for entry in bursts),
        )

    return signatures


def correlate_workload_epochs_exact(
    previous_events: list[dict],
    current_events: list[dict],
) -> set[tuple[str, str]]:
    """
    Message-aware exact traffic-correlation attack.

    Matches grouped per-message `(tx_count, ttl_sequence)` bursts and exact
    per-burst 6-decimal-place timestamps via chronological positional burst
    alignment after stripping `message_id` labels. Only unique 1-to-1 matches
    are accepted. Positional alignment does NOT prove aligned bursts belong to
    the same original message; under varying source schedules, accidental
    matches between unrelated bursts remain possible.
    """

    previous_sigs = extract_message_grouped_signatures(previous_events)
    current_sigs = extract_message_grouped_signatures(current_events)

    previous_index: dict[tuple, list[str]] = {}
    current_index: dict[tuple, list[str]] = {}

    for identity, sig in previous_sigs.items():
        key = (sig.burst_signatures, sig.per_burst_timestamps)
        previous_index.setdefault(key, []).append(identity)

    for identity, sig in current_sigs.items():
        key = (sig.burst_signatures, sig.per_burst_timestamps)
        current_index.setdefault(key, []).append(identity)

    predicted_links: set[tuple[str, str]] = set()
    for key, previous_ids in previous_index.items():
        current_ids = current_index.get(key, [])
        if len(previous_ids) == 1 and len(current_ids) == 1:
            predicted_links.add((previous_ids[0], current_ids[0]))

    return predicted_links


def _within_timing_tolerance(
    previous_gap: float,
    current_gap: float,
    timing_tolerance: float,
) -> bool:
    """
    Compare two 6-decimal-place intervals against `timing_tolerance`.

    Rounding `abs(previous_gap - current_gap)` to 6 decimal places matches the
    microsecond timestamp resolution used during event normalization and prevents
    IEEE-754 binary subtraction noise (e.g., `abs(10.3 - 10.0) = 0.3000000000000007`)
    from spuriously rejecting exact decimal boundary cases such as `0.3`.
    """

    return round(abs(previous_gap - current_gap), 6) <= timing_tolerance


def correlate_workload_epochs_approximate(
    previous_events: list[dict],
    current_events: list[dict],
    timing_tolerance: float = 0.45,
) -> set[tuple[str, str]]:
    """
    Message-aware approximate traffic-correlation attack.

    After removing `message_id` labels and sorting bursts chronologically,
    compares bursts positionally (`k`-th burst vs. `k`-th burst):
    - Exact ordered per-message `(tx_count, ttl_sequence)` bursts (`burst_signatures`)
    - Inter-message onset intervals (`onset_intervals`) within `timing_tolerance`
    - Within-burst timestamp intervals (`inner_intervals`) within `timing_tolerance`

    Boundary decision:
        Interval differences are compared via `round(abs(p - c), 6) <= timing_tolerance`
        (aligned with 6-decimal-place event rounding; baseline `correlate_epochs_approximate`
        is kept unchanged). Positional matching does NOT guarantee that matched bursts
        correspond to the same original message; under varying source schedules,
        unrelated bursts with compatible shapes and timing can match accidentally.

    Only mutually unique one-to-one matches are accepted.
    """

    if (
        not isinstance(timing_tolerance, (int, float))
        or isinstance(timing_tolerance, bool)
        or not isfinite(timing_tolerance)
        or timing_tolerance < 0
    ):
        raise ValueError("Timing tolerance must be finite and non-negative")

    previous_sigs = extract_message_grouped_signatures(previous_events)
    current_sigs = extract_message_grouped_signatures(current_events)

    candidates: dict[str, list[str]] = {}

    for previous_id, prev_sig in previous_sigs.items():
        candidates[previous_id] = []

        for current_id, curr_sig in current_sigs.items():
            if prev_sig.burst_signatures != curr_sig.burst_signatures:
                continue

            if len(prev_sig.onset_intervals) != len(curr_sig.onset_intervals):
                continue

            onset_matches = all(
                _within_timing_tolerance(prev_gap, curr_gap, timing_tolerance)
                for prev_gap, curr_gap in zip(
                    prev_sig.onset_intervals,
                    curr_sig.onset_intervals,
                )
            )
            if not onset_matches:
                continue

            inner_matches = all(
                len(prev_inner) == len(curr_inner)
                and all(
                    _within_timing_tolerance(p, c, timing_tolerance)
                    for p, c in zip(prev_inner, curr_inner)
                )
                for prev_inner, curr_inner in zip(
                    prev_sig.inner_intervals,
                    curr_sig.inner_intervals,
                )
            )
            if inner_matches:
                candidates[previous_id].append(current_id)

    reverse_candidates: dict[str, list[str]] = {}
    for previous_id, current_ids in candidates.items():
        for current_id in current_ids:
            reverse_candidates.setdefault(current_id, []).append(previous_id)

    predicted_links: set[tuple[str, str]] = set()
    for previous_id, current_ids in candidates.items():
        if len(current_ids) != 1:
            continue
        current_id = current_ids[0]
        if len(reverse_candidates[current_id]) == 1:
            predicted_links.add((previous_id, current_id))

    return predicted_links
