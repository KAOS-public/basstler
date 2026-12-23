def test_sprint(run):
    run.make(3)
    assert run.error("plan", item=1, sprint="may") == "unknown_sprint"
    run.ok("add_sprint", sprint="may", capacity=10)
    assert run.error("add_sprint", sprint="may", capacity=1) == "exists"
    assert run.ok("sprint", sprint="may") == {"items": [], "hours": 0,
                                              "progress": 100}
    for item in (1, 2, 3):
        run.ok("set_estimate", item=item, hours=4)
    run.ok("plan", item=1, sprint="may")
    run.ok("plan", item=2, sprint="may")
    assert run.error("plan", item=3, sprint="may") == "sprint_full"
    run.ok("close", item=1)
    run.ok("plan", item=3, sprint="may")
    assert run.error("reopen", item=1) == "sprint_full"
    answer = run.ok("sprint", sprint="may", first=1)
    assert answer["hours"] == 8 and answer["progress"] == 33
    assert len(answer["items"]) == 1


def test_close_sprint(run):
    run.make(2)
    for name, capacity in (("may", 10), ("june", 1)):
        run.ok("add_sprint", sprint=name, capacity=capacity)
    for item in (1, 2):
        run.ok("set_estimate", item=item, hours=2)
        run.ok("plan", item=item, sprint="may")
    run.ok("close", item=2)
    assert run.error("close_sprint", sprint="may", into="may") == "bad_value"
    assert run.error("close_sprint", sprint="may",
                     into="june") == "sprint_full"
    run.ok("close_sprint", sprint="may", into=None)
    assert run.ok("show", item=1)["sprint"] is None
    assert run.ok("show", item=2)["sprint"] == "may"
    assert run.ok("sprint", sprint="may")["progress"] == 100
    assert run.error("plan", item=1, sprint="may") == "unknown_sprint"
    assert run.error("close_sprint", sprint="may",
                     into=None) == "unknown_sprint"
    assert run.error("add_sprint", sprint="may", capacity=1) == "exists"


def test_bulk_is_all_or_nothing(run):
    run.make(2)
    run.ok("set_parent", item=2, parent=1)
    close = {"do": "close"}
    assert run("bulk", items=[2, 9], change=close) == {
        "ok": False, "error": "unknown_item", "item": 9}
    assert run.ok("show", item=2)["state"] == "open"
    assert run("bulk", items=[1, 2], change=close)["item"] == 1
    assert run.ok("bulk", items=[2, 1], change=close) == {}


def test_bulk_journals_the_whole_command(run):
    run.make()
    run.ok("bulk", items=[1, 1], change={"do": "set_priority", "priority": 1})
    assert len(run.ok("journal", item=1)["entries"]) == 1


def test_bulk_takes_only_changing_item_commands(run):
    for change in ({"do": "show"}, {"do": "create"}, {"do": "bulk"},
                   {"do": "nothing"}):
        assert run.error("bulk", items=[1], change=change) == "bad_value"
