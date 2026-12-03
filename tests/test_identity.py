
import pytest

from dconn.identity import generate_dynamic_identity


def test_same_key_and_epoch_produce_same_identity():
    key = b"A" * 32

    first = generate_dynamic_identity(key, 1)
    second = generate_dynamic_identity(key, 1)

    assert first == second


def test_different_epochs_produce_different_identities():
    key = b"A" * 32

    first = generate_dynamic_identity(key, 1)
    second = generate_dynamic_identity(key, 2)

    assert first != second


def test_different_keys_produce_different_identities():
    first = generate_dynamic_identity(b"A" * 32, 1)
    second = generate_dynamic_identity(b"B" * 32, 1)

    assert first != second


def test_identity_has_128_bit_length():
    identity = generate_dynamic_identity(b"A" * 32, 1)

    assert len(identity) == 32


def test_custom_identity_length():
    identity = generate_dynamic_identity(
        b"A" * 32,
        1,
        identity_bytes=8,
    )

    assert len(identity) == 16


def test_short_secret_is_rejected():
    with pytest.raises(ValueError):
        generate_dynamic_identity(b"short", 1)


def test_negative_epoch_is_rejected():
    with pytest.raises(ValueError):
        generate_dynamic_identity(b"A" * 32, -1)


def test_invalid_identity_length_is_rejected():
    with pytest.raises(ValueError):
        generate_dynamic_identity(b"A" * 32, 1, 33)
