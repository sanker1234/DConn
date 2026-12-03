from dataclasses import dataclass, field


@dataclass
class ObserverResult:
    observed_identities: set[str] = field(default_factory=set)
    inferred_edges: set[tuple[str, str]] = field(default_factory=set)
    observed_transmissions: int = 0


def observe_transmissions(transmissions: list[dict]) -> ObserverResult:
    """
    Simulate a passive observer.

    The observer receives only externally visible transmission
    records. It does not access the network graph or hidden node data.

    In this baseline, sender and receiver values represent stable
    visible identities.
    """

    result = ObserverResult()

    required_fields = {"sender", "receiver", "time"}

    for event in transmissions:
        if not isinstance(event, dict):
            raise ValueError("Each transmission must be a dictionary")

        if not required_fields.issubset(event):
            raise ValueError("Transmission is missing required fields")

        sender = event["sender"]
        receiver = event["receiver"]

        if sender is None or receiver is None:
            raise ValueError("Sender and receiver cannot be None")

        if sender == receiver:
            continue

        sender_id = str(sender)
        receiver_id = str(receiver)

        result.observed_identities.add(sender_id)
        result.observed_identities.add(receiver_id)

        edge = tuple(sorted((sender_id, receiver_id)))
        result.inferred_edges.add(edge)

        result.observed_transmissions += 1

    return result
