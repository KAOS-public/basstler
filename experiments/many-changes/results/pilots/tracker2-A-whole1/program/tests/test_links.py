def test_blocking(run):
    run.make(2)
    run.ok("block", item=1, blocker=2)
    run.ok("block", item=1, blocker=2)
    assert run.error("block", item=2, blocker=1) == "cycle"
    assert run.error("block", item=2, blocker=2) == "cycle"
    run.ok("start", item=1)
    assert run.error("close", item=1) == "blocked"
    run.ok("close", item=2)
    run.ok("close", item=1)
    run.ok("reopen", item=2)
    assert run.ok("show", item=1)["state"] == "done"
    run.ok("block", item=1, blocker=2)
    run.ok("unblock", item=1, blocker=2)
    assert run.error("block", item=1, blocker=2) == "wrong_state"


def test_parts_reopen_all_the_way_up(run):
    run.make(3)
    run.ok("set_parent", item=2, parent=1)
    assert run.ok("set_parent", item=3, parent=2) == {"before": None}
    assert run.error("set_parent", item=1, parent=3) == "cycle"
    assert run.error("close", item=1) == "open_parts"
    for item in (3, 2, 1):
        run.ok("close", item=item)
    run.ok("reopen", item=3)
    assert run.ok("show", item=1)["state"] == "open"
    assert run.ok("show", item=2)["state"] == "open"
    run.ok("close", item=3)
    run.ok("close", item=2)
    run.ok("close", item=1)
    run.ok("create", title="late", parent=3)
    assert run.ok("list", state="done")["items"] == []


def test_blocked_comes_before_open_parts(run):
    run.make(3)
    run.ok("set_parent", item=2, parent=1)
    run.ok("block", item=1, blocker=3)
    assert run.error("close", item=1) == "blocked"


def test_merge(run):
    run.make(4)
    run.ok("add_label", item=1, label="a")
    run.ok("set_parent", item=3, parent=1)
    run.ok("block", item=4, blocker=1)
    assert run.error("block", item=1, blocker=4) == "cycle"
    assert run.error("merge", item=1, into=1) == "bad_value"
    run.ok("merge", item=1, into=2)
    assert run.ok("show", item=2)["labels"] == ["a"]
    assert run.ok("show", item=3)["parent"] == 2
    assert run.ok("show", item=4)["blocked_by"] == [2]
    assert run.ok("show", item=1)["state"] == "done"
    assert run.error("merge", item=1, into=2) == "wrong_state"


def test_merge_cycle(run):
    run.make(2)
    run.ok("set_parent", item=2, parent=1)
    assert run.error("merge", item=1, into=2) == "cycle"
    assert run.ok("show", item=1)["state"] == "open"


def test_archive(run):
    run.make(2)
    assert run.error("archive", item=1) == "wrong_state"
    assert run.error("unarchive", item=1) == "wrong_state"
    run.ok("block", item=2, blocker=1)
    run.ok("close", item=1)
    run.ok("archive", item=1)
    assert [i["item"] for i in run.ok("list")["items"]] == [2]
    assert run.error("archive", item=1) == "archived"
    assert run.error("reopen", item=1) == "archived"
    assert run.error("unblock", item=2, blocker=1) == "archived"
    run.ok("close", item=2)
    assert run.ok("journal", item=1)["entries"][0]["field"] == "archived"
    run.ok("unarchive", item=1)


def test_archived_cannot_be_changed_indirectly(run):
    run.make(2)
    run.ok("set_parent", item=2, parent=1)
    run.ok("close", item=2)
    run.ok("close", item=1)
    run.ok("archive", item=1)
    assert run.error("reopen", item=2) == "archived"
    assert run.ok("show", item=2)["state"] == "done"


def test_merge_may_not_change_archived_waiter(run):
    run.make(4)
    run.ok("block", item=1, blocker=2)
    run.ok("close", item=2)
    run.ok("close", item=1)
    run.ok("reopen", item=2)
    run.ok("archive", item=1)
    assert run.error("merge", item=2, into=3) == "archived"
