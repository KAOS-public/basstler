def test_users_and_assign(run):
    run.make()
    run.ok("add_user", user=" ann ")
    assert run.error("add_user", user="ann") == "exists"
    assert run.error("add_user", user="x" * 13) == "bad_value"
    assert run.error("assign", item=1, user="bob") == "unknown_user"
    assert run.error("assign", item=9, user="bob") == "unknown_item"
    run.ok("assign", item=1, user="ann")
    run.ok("assign", item=1, user=None)


def test_load(run):
    run.make(3)
    run.ok("add_user", user="ann")
    assert run.ok("load", user="ann") == {"hours": 0, "count": 0,
                                          "share": 100}
    for item, hours in ((1, 1), (2, 2), (3, 9)):
        run.ok("set_estimate", item=item, hours=hours)
    run.ok("assign", item=1, user="ann")
    run.ok("assign", item=3, user="ann")
    run.ok("close", item=3)
    assert run.ok("load", user="ann") == {"hours": 1, "count": 1, "share": 33}


def test_search(run):
    run.ok("create", title="Paint the DOOR")
    run.ok("create", title="Window")
    run.ok("add_user", user="ann")
    run.ok("assign", item=2, user="ann")
    found = run.ok("search", text="door", assignee=None)["items"]
    assert [i["item"] for i in found] == [1]
    assert run.ok("search", assignee="ann", state="done")["items"] == []
    assert run.error("search", assignee="bob") == "unknown_user"


def test_protection(run):
    run.make()
    run.ok("add_user", user="ann")
    run.ok("add_user", user="gus")
    assert run.ok("set_role", user="gus", role="guest") == {"before": "member"}
    run.ok("protect", on=True)
    assert run.error("close", item=1) == "not_allowed"
    assert run.error("close", item=9, by="gus") == "not_allowed"
    assert run.error("create", title="t") == "not_allowed"
    run.ok("create", title="t", by="gus")
    run.ok("watch", item=1, user="gus", by="gus")
    run.ok("list")
    run.ok("close", item=1, by="ann")
    assert run.ok("journal", item=1)["entries"][0]["by"] == "ann"


def test_limit(run):
    run.make(3)
    run.ok("add_user", user="ann")
    for item in (1, 2):
        run.ok("assign", item=item, user="ann")
        run.ok("start", item=item)
    assert run.ok("set_limit", user="ann", limit=1) == {"before": None}
    run.ok("edit", item=1, title="still fine")
    run.ok("start", item=3)
    assert run.error("assign", item=3, user="ann") == "too_much_work"
    run.ok("close", item=1)
    assert run.error("reopen", item=9) == "unknown_item"
    assert run.ok("set_limit", user="ann", limit=None) == {"before": 1}


def test_watching_and_inbox(run):
    run.make(2)
    run.ok("add_user", user="ann")
    for item in (2, 1):
        run.ok("watch", item=item, user="ann")
        run.ok("watch", item=item, user="ann")
    run.ok("close", item=1, by="ann")
    run.ok("set_priority", item=2, priority=1)
    run.ok("bulk", items=[2, 1], change={"do": "add_label", "label": "a"})
    assert run.ok("inbox", user="ann")["notices"] == [
        {"item": 1, "field": "labels"}, {"item": 2, "field": "labels"},
        {"item": 2, "field": "priority"}]
    run.ok("unwatch", item=2, user="ann")
    run.ok("close", item=2)
    assert len(run.ok("inbox", user="ann")["notices"]) == 3
    run.ok("archive", item=1)
    assert run.ok("inbox", user="ann", first=5)["notices"] == [
        {"item": 2, "field": "labels"}, {"item": 2, "field": "priority"}]


def test_remove_user(run):
    run.make(2)
    run.ok("add_user", user="ann")
    run.ok("set_limit", user="ann", limit=0)
    run.ok("watch", item=1, user="ann")
    for item in (1, 2):
        run.ok("assign", item=item, user="ann")
    run.ok("close", item=2)
    run.ok("archive", item=2)
    run.ok("remove_user", user="ann")
    assert run.ok("show", item=1)["assignee"] is None
    assert run.ok("show", item=2)["assignee"] == "ann"
    run.ok("add_user", user="ann")
    assert run.ok("inbox", user="ann") == {"notices": []}
    run.ok("start", item=1)
    assert run.ok("inbox", user="ann") == {"notices": []}
    run.ok("unarchive", item=2)
    assert run.ok("show", item=2)["assignee"] is None
