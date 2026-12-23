import pytest

from errors import Refused
from items import DOING, OPEN, Items
from test_items import OK, journal, refused, send  # noqa: F401
from users import Users


def add_work(send, count, user="ann"):
    """Adds the user and creates `count` items assigned to them."""
    send("add_user", user=user)
    for number in range(1, count + 1):
        send("create", title=f"Task {number}")
        send("assign", item=number, user=user)


def limit(send, number, user="ann"):
    return send("set_limit", user=user, limit=number)


def state(send, number):
    return send("show", item=number)["state"]


def test_set_limit_answers_with_the_value_before(send):
    add_work(send, 0)
    assert limit(send, 2) == {**OK, "before": None}
    assert limit(send, 0) == {**OK, "before": 2}
    assert limit(send, None) == {**OK, "before": 0}
    assert limit(send, 1) == {**OK, "before": None}


@pytest.mark.parametrize("number", [-1, 1.0, "2", True])
def test_bad_limit(send, number):
    assert limit(send, number) == refused("bad_value")


def test_bad_value_comes_before_unknown_user(send):
    assert limit(send, -1) == refused("bad_value")
    assert limit(send, 1) == refused("unknown_user")
    assert limit(send, 1, user=" ") == refused("bad_value")


def test_no_more_items_than_the_limit_can_be_started(send):
    add_work(send, 3)
    limit(send, 2)
    assert send("start", item=1) == OK
    assert send("start", item=2) == OK
    assert send("start", item=3) == refused("too_much_work")
    assert state(send, 3) == "open"
    assert journal(send, 3)[0]["field"] == "assignee"
    limit(send, None)
    assert send("start", item=3) == OK


@pytest.mark.parametrize("do", ["close", "assign"])
def test_finishing_or_handing_over_makes_room(send, do):
    add_work(send, 2)
    limit(send, 1)
    send("start", item=1)
    assert send(do, item=1, user=None) == OK
    assert send("start", item=2) == OK


def test_a_started_item_cannot_be_assigned_over_the_limit(send):
    add_work(send, 1)
    send("add_user", user="bob")
    limit(send, 0, user="bob")
    send("start", item=1)
    assert send("assign", item=1, user="bob") == refused("too_much_work")
    assert send("show", item=1)["assignee"] == "ann"


def test_items_that_are_not_doing_can_be_assigned(send):
    send("add_user", user="ann")
    limit(send, 0)
    send("create", title="Task")
    assert send("assign", item=1, user="ann") == OK
    assert send("close", item=1) == OK


def test_a_lower_limit_changes_no_item(send):
    add_work(send, 3)
    send("start", item=1)
    send("start", item=2)
    limit(send, 1)
    assert [state(send, 1), state(send, 2)] == ["doing", "doing"]
    assert send("assign", item=1, user="ann") == OK
    assert send("start", item=1) == refused("wrong_state")
    assert send("start", item=3) == refused("too_much_work")
    send("close", item=1)
    assert send("start", item=3) == refused("too_much_work")


def test_limit_holds_for_starting_a_waiting_item(send):
    add_work(send, 2)
    limit(send, 0)
    send("block", item=1, blocker=2)
    assert send("close", item=1) == refused("blocked")
    assert send("start", item=1) == refused("too_much_work")


def test_archived_comes_before_too_much_work(send):
    add_work(send, 1)
    limit(send, 0)
    send("close", item=1)
    send("archive", item=1)
    assert send("start", item=1) == refused("archived")


@pytest.mark.parametrize("first, then", [
    ("state", "assignee"), ("assignee", "state")])
def test_no_way_of_changing_an_item_gets_around_the_limit(first, then):
    users = Users()
    users.add("ann")
    users.set_limit("ann", 0)
    item = Items(users).add("Roof")
    values = {"state": DOING, "assignee": "ann"}
    setattr(item, first, values[first])
    with pytest.raises(Refused, match="too_much_work"):
        setattr(item, then, values[then])
    assert item.state == OPEN or item.assignee is None
