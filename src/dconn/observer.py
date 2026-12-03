
from dataclasses import dataclass, field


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
