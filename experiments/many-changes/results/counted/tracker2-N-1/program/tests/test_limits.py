import pytest
from conftest import OK, refused


@pytest.fixture(autouse=True)
def two_users_three_items(run):
    """Items 1 to 3 are assigned to ann; bob has none."""
    run("add_user", user="ann")
    run("add_user", user="bob")
    for number, title in enumerate("abc", start=1):
        run("create", title=title)
        run("assign", item=number, user="ann")


def limit(run, value, user="ann"):
    return run("set_limit", user=user, limit=value)


def states(run):
    return [run("show", item=n)["state"] for n in (1, 2, 3)]


def test_set_limit_answers_the_limit_before(run):
    assert limit(run, 2.0, user=" ann ") == {**OK, "before": None}
    assert repr(limit(run, 0)["before"]) == "2"
    assert limit(run, None) == {**OK, "before": 0}
    assert limit(run, 1) == {**OK, "before": None}


@pytest.mark.parametrize("value, user, error", [
    (-1, "ann", "bad_value"),
    (1.5, "ann", "bad_value"),
    (-1, "eve", "bad_value"),
    (1, "eve", "unknown_user"),
])
def test_set_limit_refusals(run, value, user, error):
    assert limit(run, value, user=user) == refused(error)


def test_start_up_to_the_limit(run):
    limit(run, 2)
    assert run("start", item=1) == OK
    assert run("start", item=2) == OK
    assert run("start", item=3) == refused("too_much_work")
    assert states(run) == ["doing", "doing", "open"]
    assert run("journal", item=3, first=1)["entries"][0]["field"] == "assignee"
    run("close", item=1)
    assert run("start", item=3) == OK


def test_limit_zero_and_no_limit(run):
    limit(run, 0)
    assert run("start", item=1) == refused("too_much_work")
    limit(run, None)
    assert run("start", item=1) == OK


def test_other_users_and_nobody_are_not_limited(run):
    limit(run, 0)
    run("assign", item=1, user="bob")
    run("assign", item=2, user=None)
    assert run("start", item=1) == OK
    assert run("start", item=2) == OK


def test_assigning_a_doing_item(run):
    limit(run, 0, user="bob")
    run("start", item=1)
    assert run("assign", item=1, user="bob") == refused("too_much_work")
    assert run("show", item=1)["assignee"] == "ann"
    assert run("assign", item=2, user="bob") == OK


def test_lowering_the_limit_changes_no_items(run):
    run("start", item=1)
    run("start", item=2)
    limit(run, 0)
    assert states(run) == ["doing", "doing", "open"]
    assert run("assign", item=1, user="ann") == OK
    assert run("start", item=3) == refused("too_much_work")
    assert run("close", item=1) == OK


def test_waiting_items_count_towards_the_limit(run):
    limit(run, 0)
    run("block", item=1, blocker=2)
    assert run("start", item=1) == refused("too_much_work")


def test_earlier_errors_win(run, add_command):
    def change(item):
        item.state = {1: "done", 2: "open", 3: "doing"}[item.item]

    limit(run, 0)
    run("block", item=1, blocker=2)
    add_command("force", change)
    assert run("force") == refused("blocked")


def test_later_command_cannot_raise_above_the_limit(run, add_command):
    limit(run, 2)
    add_command("start_all", lambda item: setattr(item, "state", "doing"))
    assert run("start_all") == refused("too_much_work")
    assert states(run) == ["open"] * 3


def test_later_command_may_swap_while_above_the_limit(run, add_command):
    def swap(item):
        item.state = {1: "open", 2: "doing", 3: "open"}[item.item]

    run("start", item=1)
    limit(run, 0)
    add_command("swap", swap)
    assert run("swap") == OK
    assert states(run) == ["open", "doing", "open"]


def test_open_parts_comes_before_too_much_work(run, add_command):
    def change(item):
        item.state = {1: "done", 2: "open", 3: "doing"}[item.item]

    run("set_parent", item=2, parent=1)
    limit(run, 0)
    add_command("force", change)
    assert run("force") == refused("open_parts")


def test_only_members_may_set_limits(run):
    run("protect", on=True)
    assert limit(run, 1) == refused("not_allowed")
    assert run("set_limit", user="ann", limit=1, by="bob")["ok"]
