
import hashlib
import hmac


PROTOCOL_VERSION = 1
ANNOUNCEMENT_ID_BYTES = 16

ANNOUNCEMENT_CONTEXT = b"DConn/announcement-identity/v1"


def generate_announcement_id(
    shared_secret: bytes,
    epoch: int,
) -> str:
    """
    Generate a temporary announcement identifier.

    This identifier is cryptographically separated from the
    application identity by using a different HMAC context.
    """

    if not isinstance(shared_secret, bytes) or len(shared_secret) < 16:
        raise ValueError("Shared secret must contain at least 16 bytes")

    if not isinstance(epoch, int) or isinstance(epoch, bool) or epoch < 0:
        raise ValueError("Epoch must be a non-negative integer")

    if epoch >= 2**64:
        raise ValueError("Epoch is too large")

    epoch_data = epoch.to_bytes(8, byteorder="big")

    digest = hmac.new(
        shared_secret,
        ANNOUNCEMENT_CONTEXT + epoch_data,
        hashlib.sha256,
    ).digest()

    return digest[:ANNOUNCEMENT_ID_BYTES].hex()


def create_announcement(
    shared_secret: bytes,
    epoch: int,
) -> dict:
    """
    Create a minimum-disclosure presence announcement.

    No internal node ID, application identity or neighbour list
    is included in the announcement.
    """

    announcement_id = generate_announcement_id(
        shared_secret,
        epoch,
    )

    return {
        "announcement_id": announcement_id,
        "epoch": epoch,
        "protocol_version": PROTOCOL_VERSION,
    }


def validate_announcement(announcement: dict) -> bool:
    """
    Check whether an announcement follows the minimum-disclosure
    message format.

    This is structural validation, not cryptographic authentication.
    """

    if not isinstance(announcement, dict):
        return False

    required_fields = {
        "announcement_id",
        "epoch",
        "protocol_version",
    }

    if set(announcement.keys()) != required_fields:
        return False

    announcement_id = announcement["announcement_id"]
    epoch = announcement["epoch"]
    version = announcement["protocol_version"]

    if not isinstance(announcement_id, str):
        return False

    if len(announcement_id) != 32:
        return False

    try:
        bytes.fromhex(announcement_id)
    except ValueError:
        return False

    if not isinstance(epoch, int) or isinstance(epoch, bool):
        return False

    if not 0 <= epoch < 2**64:
        return False

    if version != PROTOCOL_VERSION:
        return False

    return True
