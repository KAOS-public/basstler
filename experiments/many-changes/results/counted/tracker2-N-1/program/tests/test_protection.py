import pytest
from conftest import OK, refused


@pytest.fixture
def protected(run):
    """Two items, a member ann, a guest gus, and protection on."""
    run("create", title="a")
    run("create", title="b")
    run("add_user", user="ann")
    run("add_user", user="gus")
    run("set_role", user="gus", role="guest")
    assert run("protect", on=True) == OK


def test_set_role_answers_the_role_before(run):
    run("add_user", user="ann")
    assert run("set_role", user=" ann ", role="guest") == {
        "ok": True, "before": "member"
    }
    assert run("set_role", user="ann", role="member") == {
        "ok": True, "before": "guest"
    }


@pytest.mark.parametrize("user, role, error", [
    ("bob", "admin", "bad_value"),
    ("ann", "Guest", "bad_value"),
    ("bob", "guest", "unknown_user"),
])
def test_set_role_refusals(run, user, role, error):
    run("add_user", user="ann")
    assert run("set_role", user=user, role=role) == refused(error)


def test_protection_is_off_at_start_and_by_is_not_checked(run):
    assert run("create", title="a", by="nobody") == {"ok": True, "item": 1}
    assert run("start", item=1) == OK


@pytest.mark.parametrize("by", [{}, {"by": None}, {"by": "bob"},
                                {"by": "gus"}, {"by": "Ann"}])
@pytest.mark.parametrize("do, fields", [
    ("start", {"item": 1}),
    ("add_user", {"user": "bob"}),
    ("set_role", {"user": "gus", "role": "member"}),
    ("protect", {"on": False}),
    ("block", {"item": 1, "blocker": 2}),
    ("set_priority", {"item": 9, "priority": 9}),
])
@pytest.mark.usefixtures("protected")
def test_only_members_may_change(run, do, fields, by):
    before = run("show", item=1)
    assert run(do, **fields, **by) == refused("not_allowed")
    assert run("show", item=1) == before
    assert run("journal", item=1)["entries"] == []


@pytest.mark.usefixtures("protected")
def test_member_may_change_and_switch_off(run):
    assert run("start", item=1, by=" ann ") == OK
    assert run("protect", on=False, by="ann") == OK
    assert run("close", item=1) == OK
    assert run("journal", item=1)["entries"] == [
        {"field": "state", "from": "doing", "to": "done", "by": None},
        {"field": "state", "from": "open", "to": "doing", "by": "ann"},
    ]


@pytest.mark.usefixtures("protected")
def test_guest_may_create_but_nobody_unnamed(run):
    assert run("create", title="c", by="gus") == {"ok": True, "item": 3}
    assert run("create", title="d", by="ann") == {"ok": True, "item": 4}
    assert run("create", title="e") == refused("not_allowed")
    assert run("create", title="e", by="bob") == refused("not_allowed")


@pytest.mark.usefixtures("protected")
def test_guest_creating_a_part_is_named_in_the_journal(run):
    run("close", item=1, by="ann")
    run("create", title="c", parent=1, by="gus")
    assert run("journal", item=1)["entries"][0] == {
        "field": "state", "from": "done", "to": "open", "by": "gus"
    }


@pytest.mark.parametrize("do, fields", [
    ("show", {"item": 1}),
    ("list", {}),
    ("search", {}),
    ("journal", {"item": 1}),
    ("load", {"user": "ann"}),
])
@pytest.mark.usefixtures("protected")
def test_reading_is_open_to_all(run, do, fields):
    assert run(do, **fields)["ok"]
    assert run(do, by="bob", **fields)["ok"]


@pytest.mark.usefixtures("protected")
def test_later_commands_are_protected(run, add_command):
    add_command("rename", lambda item: setattr(item, "title", "z"))
    assert run("rename", by="gus") == refused("not_allowed")
    assert run("rename", by="ann") == OK
    assert run("journal", item=2)["entries"][0]["by"] == "ann"


@pytest.mark.usefixtures("protected")
def test_unknown_command_comes_first(run):
    assert run("nothing") == refused("unknown_command")
