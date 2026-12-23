import pytest

from test_items import entry, journal, refused, send  # noqa: F401


@pytest.fixture
def one(send):
    """A program with item 1 and the user ann."""
    send("create", title="a")
    send("add_user", user="ann")
    return send


def assignee(one):
    return one("show", item=1)["assignee"]


def test_add_user_answers_only_ok(send):
    assert send("add_user", user="ann") == {"ok": True}


@pytest.mark.parametrize("name", ["ann", " ann\t"])
def test_a_name_in_use_exists(one, name):
    assert one("add_user", user=name) == refused("exists")


def test_case_distinguishes_users(one):
    assert one("assign", item=1, user="Ann") == refused("unknown_user")
    assert one("add_user", user="Ann") == {"ok": True}
    one("assign", item=1, user="Ann")
    assert assignee(one) == "Ann"


@pytest.mark.parametrize("name", ["", "  ", "x" * 13])
def test_bad_user_name_adds_nothing(one, name):
    assert one("add_user", user=name) == refused("bad_value")
    assert one("assign", item=1, user=name) == refused("unknown_user")


def test_user_name_length_counts_after_trimming(one):
    assert one("add_user", user=" " + "x" * 12 + " ") == {"ok": True}
    assert one("assign", item=1, user="x" * 12) == {"ok": True}


def test_assign_and_unassign(one):
    assert assignee(one) is None
    assert one("assign", item=1, user=" ann ") == {"ok": True}
    assert assignee(one) == "ann"
    assert one("assign", item=1, user=None) == {"ok": True}
    assert assignee(one) is None


def test_assign_works_on_done_items(one):
    one("close", item=1)
    assert one("assign", item=1, user="ann") == {"ok": True}


def test_unknown_user_changes_nothing(one):
    one("assign", item=1, user="ann")
    assert one("assign", item=1, user="bob") == refused("unknown_user")
    assert assignee(one) == "ann"


@pytest.mark.parametrize("user", ["ann", "bob", None])
def test_unknown_item_comes_before_unknown_user(one, user):
    assert one("assign", item=9, user=user) == refused("unknown_item")


def test_assignee_changes_are_journaled(one):
    one("assign", item=1, user=None)
    one("assign", item=1, user="ann")
    one("assign", item=1, user="ann")
    one("assign", item=1, user=None)
    assert one("journal", item=1) == journal(
        entry("assignee", "ann", None),
        entry("assignee", None, "ann"),
    )
