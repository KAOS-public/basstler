import pytest
from conftest import OK, refused


@pytest.fixture
def ann(run):
    run("create", title="a")
    run("add_user", user="ann")
    run("assign", item=1, user="ann")


def assignee(run, item=1):
    return run("show", item=item)["assignee"]


def archive(run, item=1):
    run("close", item=item)
    run("archive", item=item)


@pytest.mark.usefixtures("ann")
def test_removed_user_is_unknown(run):
    assert run("remove_user", user=" ann ") == OK
    assert run("load", user="ann") == refused("unknown_user")
    assert run("remove_user", user="ann") == refused("unknown_user")


@pytest.mark.usefixtures("ann")
def test_items_are_assigned_to_nobody_with_journal_and_notices(run):
    run("add_user", user="bob")
    run("watch", item=1, user="bob")
    run("start", item=1)
    run("remove_user", user="ann", by="bob")
    assert assignee(run) is None
    assert run("journal", item=1, first=1)["entries"] == [
        {"field": "assignee", "from": "ann", "to": None, "by": "bob"},
    ]
    assert run("inbox", user="bob", first=1)["notices"] == [
        {"item": 1, "field": "state"},
    ]


@pytest.mark.usefixtures("ann")
def test_other_users_get_a_notice_of_the_unassignment(run):
    run("add_user", user="bob")
    run("watch", item=1, user="bob")
    run("remove_user", user="ann")
    assert run("inbox", user="bob")["notices"] == [
        {"item": 1, "field": "assignee"},
    ]


@pytest.mark.usefixtures("ann")
def test_done_items_are_unassigned_too(run):
    run("close", item=1)
    run("remove_user", user="ann")
    assert assignee(run) is None


@pytest.mark.usefixtures("ann")
def test_new_user_of_the_same_name_has_nothing_of_the_old_one(run):
    run("set_role", user="ann", role="guest")
    run("set_limit", user="ann", limit=0)
    run("watch", item=1, user="ann")
    run("set_priority", item=1, priority=5)
    run("remove_user", user="ann")
    assert run("add_user", user="ann") == OK
    run("set_priority", item=1, priority=1)
    assert run("inbox", user="ann")["notices"] == []
    assert run("set_role", user="ann", role="member") == {
        "ok": True, "before": "member",
    }
    assert run("set_limit", user="ann", limit=None) == {
        "ok": True, "before": None,
    }
    assert run("search", assignee="ann")["items"] == []


@pytest.mark.usefixtures("ann")
def test_archived_item_stays_as_it_is(run):
    archive(run)
    entries = run("journal", item=1)["entries"]
    assert run("remove_user", user="ann") == OK
    assert assignee(run) == "ann"
    assert run("journal", item=1)["entries"] == entries


@pytest.mark.usefixtures("ann")
@pytest.mark.parametrize("name_reused", [False, True])
def test_unarchived_item_of_a_removed_user_is_nobodys(run, name_reused):
    archive(run)
    run("remove_user", user="ann")
    if name_reused:
        run("add_user", user="ann")
    assert run("unarchive", item=1) == OK
    assert assignee(run) is None


@pytest.mark.usefixtures("ann")
def test_new_user_keeps_an_item_archived_again(run):
    archive(run)
    run("remove_user", user="ann")
    run("unarchive", item=1)
    run("add_user", user="ann")
    run("assign", item=1, user="ann")
    run("archive", item=1)
    run("unarchive", item=1)
    assert assignee(run) == "ann"


@pytest.mark.usefixtures("ann")
def test_refused_bulk_unarchive_keeps_what_is_remembered(run):
    archive(run)
    run("remove_user", user="ann")
    change = {"do": "unarchive"}
    assert not run("bulk", items=[1, 9], change=change)["ok"]
    assert assignee(run) == "ann"
    run("unarchive", item=1)
    assert assignee(run) is None


@pytest.mark.usefixtures("ann")
def test_protection(run):
    run("add_user", user="bob")
    run("set_role", user="bob", role="guest")
    run("protect", on=True, by="ann")
    assert run("remove_user", user="ann", by="bob") == refused("not_allowed")
    assert run("remove_user", user="ann", by="ann") == OK
    assert run("create", title="b", by="ann") == refused("not_allowed")


@pytest.mark.usefixtures("ann")
def test_bulk_cannot_remove_users(run):
    change = {"do": "remove_user", "user": "ann"}
    assert run("bulk", items=[1], change=change) == refused("bad_value")
