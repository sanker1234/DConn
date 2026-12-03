
from dconn.neighbour_policy import (
    create_announcement,
    generate_announcement_id,
    validate_announcement,
)


def test_same_key_and_epoch_produce_same_announcement_id():
    key = b"A" * 32

    assert generate_announcement_id(key, 1) == (
        generate_announcement_id(key, 1)
    )


def test_different_epochs_produce_different_ids():
    key = b"A" * 32

    assert generate_announcement_id(key, 1) != (
        generate_announcement_id(key, 2)
    )


def test_announcement_has_only_required_fields():
    announcement = create_announcement(b"A" * 32, 1)

    assert set(announcement) == {
        "announcement_id",
        "epoch",
        "protocol_version",
    }


def test_announcement_does_not_expose_neighbours():
    announcement = create_announcement(b"A" * 32, 1)

    assert "neighbours" not in announcement
    assert "neighbor_list" not in announcement
    assert "node_id" not in announcement


def test_valid_announcement_is_accepted():
    announcement = create_announcement(b"A" * 32, 1)

    assert validate_announcement(announcement)


def test_announcement_with_extra_field_is_rejected():
    announcement = create_announcement(b"A" * 32, 1)
    announcement["neighbours"] = [1, 2, 3]

    assert not validate_announcement(announcement)


def test_invalid_epoch_is_rejected():
    try:
        create_announcement(b"A" * 32, -1)
        assert False, "Expected ValueError"
    except ValueError:
        pass


def test_short_secret_is_rejected():
    try:
        create_announcement(b"short", 1)
        assert False, "Expected ValueError"
    except ValueError:
        pass
