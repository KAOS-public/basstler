import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def items(run):
    """Five open items without any links."""
    for title in "abcde":
        run("create", title=title)
    return run


def field(run, number, name):
    return run("show", item=number)[name]


def snapshot(run):
    return [(run("show", item=number), run("journal", item=number))
            for number in range(1, 6)]


def merge(run, item=1, into=2):
    return run("merge", item=item, into=into)


def assert_refused(run, code, item=1, into=2):
    before = snapshot(run)
    assert merge(run, item, into) == refused(code)
    assert snapshot(run) == before


def test_everything_moves(items):
    items("add_label", item=1, label="x")
    items("add_label", item=1, label="z")
    items("add_label", item=2, label="y")
    items("add_label", item=2, label="z")
    items("set_parent", item=3, parent=1)
    items("block", item=4, blocker=1)
    items("block", item=5, blocker=1)
    items("block", item=5, blocker=2)
    items("block", item=1, blocker=3)
    items("start", item=1)
    assert merge(items) == OK
    assert field(items, 2, "labels") == ["x", "y", "z"]
    assert field(items, 1, "labels") == ["x", "z"]
    assert field(items, 3, "parent") == 2
    assert field(items, 4, "blocked_by") == [2]
    assert field(items, 5, "blocked_by") == [2]
    assert field(items, 1, "blocked_by") == []
    assert field(items, 2, "blocked_by") == []
    assert field(items, 1, "state") == "done"
    assert field(items, 2, "state") == "open"


def test_journal_carries_giver(items):
    items("add_user", user="ann")
    items("block", item=1, blocker=3)
    assert items("merge", item=1, into=2, by="ann") == OK
    assert items("journal", item=1)["entries"][1:] == [
        {"field": "blocked_by", "from": [3], "to": [], "by": "ann"},
        {"field": "state", "from": "open", "to": "done", "by": "ann"},
    ]


@pytest.mark.parametrize("number", [1, 9])
def test_same_item_twice(items, number):
    assert merge(items, number, float(number)) == refused("bad_value")


@pytest.mark.parametrize("item, into", [(9, 1), (1, 9)])
def test_unknown_item(items, item, into):
    assert_refused(items, "unknown_item", item, into)


@pytest.mark.parametrize("done", [1, 2])
def test_done_item(items, done):
    items("close", item=done)
    assert_refused(items, "wrong_state")


@pytest.mark.parametrize("links", [
    [("block", 2, 1)],
    [("block", 2, 3), ("block", 3, 1)],
    [("set_parent", 2, 1)],
    [("set_parent", 2, 3), ("set_parent", 3, 1)],
])
def test_cycle(items, links):
    for do, item, other in links:
        name = "blocker" if do == "block" else "parent"
        assert items(do, item=item, **{name: other}) == OK
    assert_refused(items, "cycle")


def test_item_below_and_waiting_for_into(items):
    items("set_parent", item=1, parent=2)
    items("block", item=1, blocker=2)
    assert merge(items) == OK
    assert field(items, 1, "parent") == 2


def make_done_waiter(run):
    """Item 3 is done and waits for item 1, which is open again."""
    run("block", item=3, blocker=1)
    run("close", item=1)
    run("close", item=3)
    run("reopen", item=1)


def test_done_item_gets_no_new_blocker(items):
    make_done_waiter(items)
    assert_refused(items, "wrong_state")


def test_done_item_that_waits_for_both(items):
    items("block", item=3, blocker=2)
    items("block", item=3, blocker=1)
    items("close", item=1)
    items("close", item=2)
    items("close", item=3)
    items("reopen", item=1)
    items("reopen", item=2)
    assert merge(items) == OK
    assert field(items, 3, "blocked_by") == [2]


@pytest.mark.parametrize("link", ["waiter", "part"])
def test_archived_item_that_would_change(items, link):
    if link == "waiter":
        make_done_waiter(items)
    else:
        items("set_parent", item=3, parent=1)
        items("close", item=3)
    items("archive", item=3)
    assert_refused(items, "archived")
    items("close", item=2)
    assert_refused(items, "archived")


def test_protection(items):
    items("add_user", user="gus")
    items("set_role", user="gus", role="guest")
    items("protect", on=True)
    assert items("merge", item=1, into=2, by="gus") == refused("not_allowed")


def test_doing_item_frees_the_limit(items):
    items("add_user", user="ann")
    items("assign", item=1, user="ann")
    items("set_limit", user="ann", limit=1)
    items("start", item=1)
    assert merge(items) == OK
    items("assign", item=3, user="ann")
    assert items("start", item=3) == OK
