import pytest
from conftest import OK, refused


@pytest.fixture
def watched(run, three_items):
    """Three items and the users ann and bob; ann watches items 1 and 2."""
    run("add_user", user="ann")
    run("add_user", user="bob")
    run("watch", item=2, user="ann")
    run("watch", item=1, user=" ann ")


def notice(item, field):
    return {"item": item, "field": field}


def notices(run, user="ann", **fields):
    return run("inbox", user=user, **fields)["notices"]


@pytest.mark.usefixtures("watched")
def test_one_notice_per_entry_of_a_watched_item_newest_first(run):
    run("start", item=1)
    run("set_priority", item=3, priority=1)
    run("set_priority", item=2, priority=1, by="bob")
    assert notices(run) == [notice(2, "priority"), notice(1, "state")]
    assert notices(run, user="bob") == []


@pytest.mark.usefixtures("watched")
def test_no_notice_for_the_own_command(run):
    run("start", item=1, by=" ann ")
    assert notices(run) == []
    assert len(run("journal", item=1)["entries"]) == 1


@pytest.mark.usefixtures("watched")
def test_watching_twice_and_unwatching_twice(run):
    assert run("watch", item=1, user="ann") == OK
    run("start", item=1)
    assert run("unwatch", item=1, user="ann") == OK
    assert run("unwatch", item=1, user="ann") == OK
    assert run("unwatch", item=3, user="ann") == OK
    run("close", item=1)
    assert notices(run) == [notice(1, "state")]


@pytest.mark.usefixtures("watched")
def test_only_entries_written_while_watching_count(run):
    run("start", item=3)
    run("watch", item=3, user="ann")
    assert notices(run) == []
    assert run("journal", item=3)["entries"] != []


@pytest.mark.usefixtures("watched")
def test_several_items_stand_in_the_order_of_their_numbers(run):
    run("add_label", item=3, label="x")
    run("set_priority", item=1, priority=5)
    run("bulk", items=[2, 1], change={"do": "close"})
    assert notices(run) == [
        notice(1, "state"), notice(2, "state"), notice(1, "priority"),
    ]


@pytest.mark.usefixtures("watched")
def test_changes_that_follow_from_a_command_are_noticed(run):
    run("set_parent", item=3, parent=1)
    run("close", item=3)
    run("close", item=1)
    run("reopen", item=3)
    assert notices(run, first=1) == [notice(1, "state")]


@pytest.mark.usefixtures("watched")
def test_several_fields_of_one_item(run):
    run("block", item=1, blocker=3)
    run("add_label", item=1, label="x")
    run("merge", item=1, into=2)
    assert notices(run, first=3) == [
        notice(1, "blocked_by"), notice(1, "state"), notice(2, "labels"),
    ]


@pytest.mark.usefixtures("watched")
def test_refused_commands_give_no_notice_and_start_no_watching(run):
    run("close", item=2)
    assert run("bulk", items=[1, 2], change={"do": "close"})["ok"] is False
    change = {"do": "watch", "user": "bob"}
    assert run("bulk", items=[1, 9], change=change)["ok"] is False
    run("start", item=1)
    assert notices(run) == [notice(1, "state"), notice(2, "state")]
    assert notices(run, user="bob") == []


@pytest.mark.usefixtures("watched")
def test_bulk_can_watch_and_unwatch(run):
    change = {"do": "watch", "user": "bob"}
    assert run("bulk", items=[1, 3], change=change) == OK
    run("start", item=3)
    assert notices(run, user="bob") == [notice(3, "state")]
    change = {"do": "unwatch", "user": "bob"}
    assert run("bulk", items=[1, 3], change=change) == OK
    run("close", item=3)
    assert len(notices(run, user="bob")) == 1


@pytest.mark.usefixtures("watched")
def test_guests_may_watch_and_others_may_not(run):
    run("set_role", user="bob", role="guest")
    run("protect", on=True)
    assert run("watch", item=1, user="bob", by="bob") == OK
    assert run("unwatch", item=1, user="bob", by="bob") == OK
    for do in ("watch", "unwatch"):
        assert run(do, item=1, user="bob") == refused("not_allowed")
    assert run("inbox", user="bob") == {"ok": True, "notices": []}


@pytest.mark.usefixtures("watched")
@pytest.mark.parametrize("do", ["watch", "unwatch"])
def test_errors_of_watch_and_unwatch(run, do):
    assert run(do, item=9, user="eve") == refused("unknown_item")
    assert run(do, item=1, user="eve") == refused("unknown_user")
    run("close", item=1)
    run("archive", item=1)
    assert run(do, item=1, user="ann") == refused("archived")


@pytest.mark.usefixtures("watched")
def test_errors_of_inbox(run):
    assert run("inbox", user="eve") == refused("unknown_user")
    assert run("inbox", user="eve", first=0) == refused("bad_value")
