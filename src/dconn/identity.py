
import hashlib
import hmac


def generate_dynamic_identity(
    shared_secret: bytes,
    epoch: int,
    identity_bytes: int = 16,
) -> str:
    """
    Generate an epoch-based dynamic application identity.

    The same shared secret and epoch produce the same identity.
    A different epoch produces a different identity.

    Args:
        shared_secret: Secret key shared between communicating peers.
        epoch: Current identity epoch (non-negative integer).
        identity_bytes: Number of output bytes (default: 16 = 128 bits).

    Returns:
        Dynamic identity as a hexadecimal string.
    """

    if not isinstance(shared_secret, bytes) or len(shared_secret) < 16:
        raise ValueError("Shared secret must contain at least 16 bytes")

    if not isinstance(epoch, int) or isinstance(epoch, bool) or epoch < 0:
        raise ValueError("Epoch must be a non-negative integer")

    if not isinstance(identity_bytes, int) or isinstance(identity_bytes, bool):
        raise ValueError("Identity length must be an integer")

    if not 1 <= identity_bytes <= 32:
        raise ValueError("Identity length must be between 1 and 32 bytes")

    # Domain separation prevents reuse for unrelated purposes.
    context = b"DConn/application-identity/v1"

    # Encode the epoch as an unsigned 64-bit integer.
    epoch_data = epoch.to_bytes(8, byteorder="big")

    # Derive the identity using HMAC-SHA256.
    digest = hmac.new(
        shared_secret,
        context + epoch_data,
        hashlib.sha256,
    ).digest()

    # Truncate the digest to the requested identity length.
    return digest[:identity_bytes].hex()
