"""Requirement 11: estimates."""
import pytest


def refused(code):
    return {"ok": False, "error": code}


def load(hours, count, share):
    return {"ok": True, "hours": hours, "count": count, "share": share}


@pytest.fixture
def work(run):
    """Items 1 and 2 are ann's, with 1 and 4 hours; item 3 has 10 hours."""
    run("add_user", user="ann")
    for number, hours in enumerate((1, 4, 10), start=1):
        run("create", title="a")
        run("set_estimate", item=number, hours=hours)
    run("assign", item=1, user="ann")
    run("assign", item=2, user="ann")
    return run


def test_estimate_starts_at_zero(run):
    run("create", title="a")
    assert run("show", item=1)["estimate"] == 0


def test_set_estimate(work):
    assert work("set_estimate", item=1, hours=7.0) == {"ok": True, "before": 1}
    assert repr(work("show", item=1)["estimate"]) == "7"
    assert work("set_estimate", item=1, hours=0) == {"ok": True, "before": 7}
    assert work("journal", item=1)["entries"][0] == {
        "field": "estimate", "from": 7, "to": 0, "by": None}


@pytest.mark.parametrize("hours", [-1, 1.5, float("inf"), float("nan")])
def test_bad_hours(work, hours):
    assert work("set_estimate", item=1, hours=hours) == refused("bad_value")
    assert work("set_estimate", item=9, hours=hours) == refused("bad_value")
    assert work("show", item=1)["estimate"] == 1


def test_unknown_item(work):
    assert work("set_estimate", item=9, hours=1) == refused("unknown_item")


def test_archived_item_keeps_its_estimate(work):
    work("close", item=1)
    work("archive", item=1)
    assert work("set_estimate", item=1, hours=2) == refused("archived")
    assert work("show", item=1)["estimate"] == 1


def test_load_rounds_the_share_down(work):
    assert work("load", user=" ann ") == load(5, 2, 33)


def test_started_items_count(work):
    work("start", item=1)
    assert work("load", user="ann") == load(5, 2, 33)


def test_done_items_count_nowhere(work):
    work("close", item=2)
    assert work("load", user="ann") == load(1, 1, 9)
    work("close", item=3)
    assert work("load", user="ann") == load(1, 1, 100)
    work("archive", item=2)
    assert work("load", user="ann") == load(1, 1, 100)


def test_done_item_counts_again_when_reopened(work):
    work("close", item=2)
    work("set_estimate", item=2, hours=9)
    work("reopen", item=2)
    assert work("load", user="ann") == load(10, 2, 50)


@pytest.mark.parametrize("hours, share", [(0, 100), (3, 0)])
def test_load_of_a_user_without_items(run, hours, share):
    run("add_user", user="ann")
    run("create", title="a")
    run("set_estimate", item=1, hours=hours)
    assert run("load", user="ann") == load(0, 0, share)


@pytest.mark.parametrize("user, code", [
    ("bob", "unknown_user"), (" ", "bad_value"), ("x" * 13, "bad_value")])
def test_load_refusals(work, user, code):
    assert work("load", user=user) == refused(code)
