import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def assignee(run):
    return run("show", item=1)["assignee"]


def journal(run):
    return run("journal", item=1)["entries"]


def entry(old, new):
    return {"field": "assignee", "from": old, "to": new, "by": None}


def test_add_user_refuses_a_name_in_use(run):
    assert run("add_user", user="ann") == OK
    assert run("add_user", user="ann") == refused("exists")


@pytest.mark.parametrize("name", ["Ann", " ann", "ann ", ""])
def test_user_names_are_taken_as_sent(run, name):
    run("add_user", user="ann")
    assert run("add_user", user=name) == OK
    run("create", title="a")
    assert run("assign", item=1, user=name) == OK
    assert assignee(run) == name


@pytest.mark.parametrize("state_change", [None, "start", "close"])
def test_assign_changes_only_the_assignee_in_any_state(run, state_change):
    run("add_user", user="ann")
    run("create", title="a")
    if state_change:
        run(state_change, item=1)
    before = run("show", item=1)
    assert before["assignee"] is None
    assert run("assign", item=1, user="ann") == OK
    assert run("show", item=1) == {**before, "assignee": "ann"}


def test_assignments_are_journaled_only_on_change(run):
    run("add_user", user="ann")
    run("add_user", user="bob")
    run("create", title="a")
    for user in [None, "ann", "ann", "bob", None]:
        assert run("assign", item=1, user=user) == OK
    assert journal(run) == [
        entry(None, "ann"), entry("ann", "bob"), entry("bob", None),
    ]


def test_unknown_user_changes_nothing(run):
    run("add_user", user="ann")
    run("create", title="a")
    run("assign", item=1, user="ann")
    before = journal(run)
    assert run("assign", item=1, user="Ann") == refused("unknown_user")
    assert assignee(run) == "ann"
    assert journal(run) == before


@pytest.mark.parametrize("user", ["nobody", None])
def test_unknown_item_comes_before_unknown_user(run, user):
    assert run("assign", item=1, user=user) == refused("unknown_item")


def test_lists_do_not_show_the_assignee(run):
    run("add_user", user="ann")
    run("create", title="a")
    run("assign", item=1, user="ann")
    assert "assignee" not in run("list")["items"][0]
