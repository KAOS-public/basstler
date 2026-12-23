import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def load(hours, count):
    return {"ok": True, "hours": hours, "count": count}


@pytest.fixture
def ann(run):
    """User ann and one item, not assigned."""
    run("add_user", user="ann")
    run("create", title="a")
    return run


def estimate(run):
    return run("show", item=1)["estimate"]


def test_set_estimate_in_any_state_and_journal(ann):
    assert estimate(ann) == 0
    assert ann("set_estimate", item=1, hours=5.0) == OK
    assert type(estimate(ann)) is int
    assert ann("set_estimate", item=1, hours=5) == OK
    ann("close", item=1)
    assert ann("set_estimate", item=1, hours=0) == OK
    entries = ann("journal", item=1)["entries"]
    assert [entry for entry in entries if entry["field"] == "estimate"] == [
        {"field": "estimate", "from": 0, "to": 5, "by": None},
        {"field": "estimate", "from": 5, "to": 0, "by": None},
    ]


@pytest.mark.parametrize("hours", [-1, 2.5, -0.5, float("inf"), float("nan")])
@pytest.mark.parametrize("item", [1, 9])
def test_bad_hours(ann, item, hours):
    answer = ann("set_estimate", item=item, hours=hours)
    assert answer == refused("bad_value")
    assert estimate(ann) == 0


def test_unknown_and_archived_item(ann):
    assert ann("set_estimate", item=9, hours=1) == refused("unknown_item")
    ann("close", item=1)
    ann("archive", item=1)
    assert ann("set_estimate", item=1, hours=0) == refused("archived")


def test_load_sums_the_items_of_the_user_that_are_not_done(ann):
    ann("add_user", user="bob")
    assert ann("load", user="ann") == load(0, 0)
    # items 2 to 6: a part, a doing one, one without estimate, done, bob's
    ann("create", title="b", parent=1)
    for title in "cdef":
        ann("create", title=title)
    for number, hours in [(1, 1), (2, 2), (3, 4), (5, 8), (6, 16)]:
        ann("set_estimate", item=number, hours=hours)
    for number in (1, 2, 3, 4, 5):
        ann("assign", item=number, user="ann")
    ann("assign", item=6, user="bob")
    ann("start", item=3)
    ann("block", item=1, blocker=6)
    ann("close", item=5)
    assert ann("load", user="ann") == load(7, 4)
    ann("archive", item=5)
    assert ann("load", user="ann") == load(7, 4)
    assert ann("load", user="bob") == load(16, 1)


def test_load_of_unknown_user(ann):
    assert ann("load", user="Ann") == refused("unknown_user")


def test_lists_do_not_show_the_estimate(ann):
    assert "estimate" not in ann("list")["items"][0]
