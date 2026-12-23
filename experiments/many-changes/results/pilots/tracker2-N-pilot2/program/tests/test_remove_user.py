import pytest

from helpers import refused, run


def send(tracker, do, **fields):
    return tracker.handle({"do": do, **fields})


def assignee(tracker, number=1):
    return run(tracker, "show", number)["assignee"]


def remove(tracker, user="ann", **fields):
    return send(tracker, "remove_user", user=user, **fields)


@pytest.fixture
def with_ann(tracker):
    """Item 1 is assigned to ann and watched by ann; bob watches it too."""
    for user in ("ann", "bob"):
        send(tracker, "add_user", user=user)
        run(tracker, "watch", user=user)
    run(tracker, "assign", user="ann")
    return tracker


@pytest.fixture
def with_archived(with_ann):
    run(with_ann, "close")
    run(with_ann, "archive")
    return with_ann


@pytest.mark.parametrize("do", ["start", "close"])
def test_items_are_assigned_to_nobody(with_ann, do):
    run(with_ann, do)
    assert remove(with_ann, " ann ", by="bob") == {"ok": True}
    assert assignee(with_ann) is None
    assert run(with_ann, "journal")["entries"][0] == {
        "field": "assignee", "from": "ann", "to": None, "by": "bob"}
    inbox = send(with_ann, "inbox", user="bob")["notices"]
    assert inbox[0] == {"item": 1, "field": "state"}


def test_removed_user_is_unknown(with_ann):
    remove(with_ann)
    assert remove(with_ann) == refused("unknown_user")
    assert send(with_ann, "load", user="ann") == refused("unknown_user")


def test_new_user_has_nothing_of_the_old_one(with_ann):
    send(with_ann, "set_limit", user="ann", limit=0)
    send(with_ann, "set_role", user="ann", role="guest")
    remove(with_ann)
    assert send(with_ann, "add_user", user="ann") == {"ok": True}
    assert send(with_ann, "inbox", user="ann")["notices"] == []
    run(with_ann, "set_priority", priority=1)
    assert send(with_ann, "inbox", user="ann")["notices"] == []
    assert send(with_ann, "set_role", user="ann",
                role="member")["before"] == "member"
    assert send(with_ann, "set_limit", user="ann",
                limit=None)["before"] is None


def test_archived_item_stays_as_it_is(with_archived):
    entries = run(with_archived, "journal")
    remove(with_archived)
    assert assignee(with_archived) == "ann"
    assert run(with_archived, "journal") == entries


@pytest.mark.parametrize("name_reused", [False, True])
def test_unarchived_item_of_removed_user_has_nobody(with_archived,
                                                    name_reused):
    remove(with_archived)
    if name_reused:
        send(with_archived, "add_user", user="ann")
    assert run(with_archived, "unarchive") == {"ok": True}
    assert assignee(with_archived) is None


def test_refused_bulk_keeps_the_item_of_a_removed_user(with_archived):
    remove(with_archived)
    answer = send(with_archived, "bulk", items=[1, 9],
                  change={"do": "unarchive"})
    assert answer == {**refused("unknown_item"), "item": 9}
    assert assignee(with_archived) == "ann"
    run(with_archived, "unarchive")
    assert assignee(with_archived) is None


def test_protection(with_ann):
    send(with_ann, "set_role", user="bob", role="guest")
    send(with_ann, "protect", on=True)
    assert remove(with_ann, by="bob") == refused("not_allowed")
    assert remove(with_ann) == refused("not_allowed")
    assert remove(with_ann, by="ann") == {"ok": True}
