import pytest

from test_items import OK, entry, journal, refused, send  # noqa: F401


def load(send, user="ann"):
    answer = send("load", user=user)
    assert answer.pop("ok"), answer
    return answer


def add(send, user, hours):
    """Creates an item with that estimate, assigned to the user."""
    number = send("create", title="Task")["item"]
    send("assign", item=number, user=user)
    assert send("set_estimate", item=number, hours=hours)["ok"]
    return number


@pytest.fixture
def team(send):
    send("add_user", user="ann")
    send("add_user", user="bob")
    return send


def test_set_estimate_answers_with_the_value_before(send):
    send("create", title="Door")
    assert send("show", item=1)["estimate"] == 0
    assert send("set_estimate", item=1, hours=5) == {**OK, "before": 0}
    assert send("set_estimate", item=1, hours=0) == {**OK, "before": 5}
    assert send("show", item=1)["estimate"] == 0
    assert journal(send) == [
        entry("estimate", 5, 0), entry("estimate", 0, 5)]


@pytest.mark.parametrize("hours", [-1, 1.5, 2.0, "2", True, None, [2]])
def test_set_estimate_refuses_bad_values(send, hours):
    send("create", title="Door")
    assert send("set_estimate", item=1, hours=hours) == refused("bad_value")
    assert send("set_estimate", item=9, hours=hours) == refused("bad_value")
    assert send("show", item=1)["estimate"] == 0


def test_set_estimate_refuses_unknown_and_archived_items(send):
    assert send("set_estimate", item=1, hours=1) == refused("unknown_item")
    send("create", title="Door")
    send("close", item=1)
    send("archive", item=1)
    assert send("set_estimate", item=1, hours=1) == refused("archived")


def test_load_of_a_user(team):
    add(team, "ann", 1)
    add(team, "ann", 0)
    add(team, "bob", 1)
    add(team, None, 1)
    assert load(team, " ann ") == {"hours": 1, "count": 2, "share": 33}
    assert load(team, "bob") == {"hours": 1, "count": 1, "share": 33}


def test_done_items_count_nowhere_until_reopened(team):
    number = add(team, "ann", 6)
    add(team, "ann", 1)
    add(team, "bob", 3)
    team("close", item=number)
    assert load(team) == {"hours": 1, "count": 1, "share": 25}
    assert team("set_estimate", item=number, hours=9) == {**OK, "before": 6}
    assert load(team) == {"hours": 1, "count": 1, "share": 25}
    team("archive", item=number)
    assert load(team) == {"hours": 1, "count": 1, "share": 25}
    team("unarchive", item=number)
    team("reopen", item=number)
    assert load(team) == {"hours": 10, "count": 2, "share": 76}


def test_share_is_100_when_there_are_no_hours(team):
    assert load(team) == {"hours": 0, "count": 0, "share": 100}
    add(team, "bob", 0)
    assert load(team) == {"hours": 0, "count": 0, "share": 100}


@pytest.mark.parametrize("user, code", [
    (None, "bad_value"), (" ", "bad_value"), (1, "bad_value"),
    ("bob", "unknown_user")])
def test_load_refusals(send, user, code):
    assert send("load", user=user) == refused(code)
