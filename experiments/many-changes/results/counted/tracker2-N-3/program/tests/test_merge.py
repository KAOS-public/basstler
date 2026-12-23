"""Requirement 14: merging."""
import pytest

OK = {"ok": True}


@pytest.fixture
def three(run):
    for title in ("a", "b", "c"):
        run("create", title=title)
    return run


def everything(run):
    return [(run("show", item=number), run("journal", item=number))
            for number in range(1, 5)]


def assert_refused(run, code, **fields):
    before = everything(run)
    answer = run("merge", **{"item": 1, "into": 2, **fields})
    assert answer == {"ok": False, "error": code}
    assert everything(run) == before


def test_merge_hands_everything_over(three):
    three("create", title="d")
    three("add_label", item=1, label="x")
    three("add_label", item=1, label="both")
    three("add_label", item=2, label="y")
    three("add_label", item=2, label="both")
    three("set_parent", item=3, parent=1)
    three("block", item=4, blocker=1)
    three("block", item=4, blocker=2)
    three("block", item=1, blocker=3)
    assert three("merge", item=1, into=2) == OK
    assert three("show", item=2)["labels"] == ["both", "x", "y"]
    assert three("show", item=2)["state"] == "open"
    assert three("show", item=3)["parent"] == 2
    assert three("show", item=4)["blocked_by"] == [2]
    first = three("show", item=1)
    assert (first["state"], first["blocked_by"], first["labels"]) == (
        "done", [], ["both", "x"])
    assert [entry["field"] for entry in
            three("journal", item=1)["entries"][:2]] == ["blocked_by", "state"]


@pytest.mark.parametrize("item", [1, 9])
def test_same_item_twice(three, item):
    assert_refused(three, "bad_value", item=item, into=item)


@pytest.mark.parametrize("fields", [{"item": 9}, {"into": 9}])
def test_unknown_item(three, fields):
    assert_refused(three, "unknown_item", **fields)


@pytest.mark.parametrize("done", [1, 2])
def test_done_item(three, done):
    three("close", item=done)
    assert_refused(three, "wrong_state")


@pytest.mark.parametrize("links", [
    [("block", 2, 1)],
    [("block", 2, 3), ("block", 3, 1)],
    [("set_parent", 2, 1)],
    [("set_parent", 2, 3), ("set_parent", 3, 1)]])
def test_cycle(three, links):
    for do, item, other in links:
        name = "blocker" if do == "block" else "parent"
        assert three(do, item=item, **{name: other})["ok"]
    assert_refused(three, "cycle")


def test_item_below_or_waiting_for_the_other_can_be_merged(three):
    three("set_parent", item=1, parent=2)
    three("block", item=1, blocker=2)
    assert three("merge", item=1, into=2) == OK


@pytest.mark.parametrize("do, fields", [
    ("set_parent", {"item": 3, "parent": 1}),
    ("block", {"item": 3, "blocker": 1})])
@pytest.mark.parametrize("also", [None, "done", "cycle"])
def test_archived_item_that_would_change(three, do, fields, also):
    three(do, **fields)
    if also == "cycle":
        three("create", title="d")
        three("block", item=4, blocker=1)
        three("block", item=2, blocker=4)
    if also == "done":
        three("close", item=2)
    if do == "block":
        three("close", item=1)
        three("close", item=3)
        three("reopen", item=1)
    else:
        three("close", item=3)
    assert three("archive", item=3) == OK
    assert_refused(three, "archived")


@pytest.mark.parametrize("fields", [{"item": 1}, {"into": 1}])
def test_archived_item_named(three, fields):
    three("close", item=1)
    three("archive", item=1)
    other = {"item": 2, "into": 3, **fields}
    assert three("merge", **other) == {"ok": False, "error": "archived"}


def test_protected(three):
    three("add_user", user="ann")
    three("set_role", user="ann", role="guest")
    three("protect", on=True)
    assert_refused(three, "not_allowed", by="ann")
