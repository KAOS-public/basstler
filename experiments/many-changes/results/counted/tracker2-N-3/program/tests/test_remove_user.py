"""Requirement 20: removing users."""
import pytest

OK = {"ok": True}


@pytest.fixture
def world(run):
    """Items 1 and 2, both ann's, and the users ann and bob."""
    run("add_user", user="ann")
    run("add_user", user="bob")
    for number, title in enumerate("ab", start=1):
        run("create", title=title)
        run("assign", item=number, user="ann")
    return run


def refused(code):
    return {"ok": False, "error": code}


def assignee(run, item=1):
    return run("show", item=item)["assignee"]


def archive(run, item=1):
    run("close", item=item)
    run("archive", item=item)


def test_items_are_assigned_to_nobody(world):
    world("assign", item=2, user="bob")
    world("watch", item=1, user="bob")
    assert world("remove_user", user=" ann ", by="bob") == OK
    assert assignee(world) is None
    assert assignee(world, 2) == "bob"
    assert world("journal", item=1)["entries"][0] == {
        "field": "assignee", "from": "ann", "to": None, "by": "bob"}
    assert world("inbox", user="bob")["notices"] == []
    world("remove_user", user="bob")
    assert assignee(world, 2) is None


def test_others_are_told_of_the_unassigning(world):
    world("watch", item=2, user="bob")
    world("watch", item=1, user="bob")
    world("remove_user", user="ann")
    assert world("inbox", user="bob")["notices"] == [
        {"item": 1, "field": "assignee"}, {"item": 2, "field": "assignee"}]


def test_removed_user_is_unknown(world):
    world("remove_user", user="ann")
    for do in ("remove_user", "inbox", "load"):
        assert world(do, user="ann") == refused("unknown_user")
    assert world("create", title="c", by="ann") == refused("unknown_user")


def test_archived_items_stay_as_they_are(world):
    archive(world)
    before = world("show", item=1), world("journal", item=1)
    assert world("remove_user", user="ann") == OK
    assert (world("show", item=1), world("journal", item=1)) == before


@pytest.mark.parametrize("again", [False, True])
def test_unarchived_item_of_a_removed_user_is_nobodys(world, again):
    archive(world)
    world("remove_user", user="ann")
    if again:
        world("add_user", user="ann")
        assert assignee(world) == "ann"  # still archived, so unchanged
    assert world("unarchive", item=1) == OK
    assert assignee(world) is None


def test_new_assignee_survives_archiving_again(world):
    archive(world)
    world("remove_user", user="ann")
    world("add_user", user="ann")
    world("unarchive", item=1)
    world("assign", item=1, user="ann")
    world("archive", item=1)
    world("unarchive", item=1)
    assert assignee(world) == "ann"


def test_new_user_has_nothing_of_the_old_one(world):
    world("set_role", user="ann", role="guest")
    world("set_limit", user="ann", limit=0)
    world("watch", item=1, user="ann")
    world("set_priority", item=1, priority=5)
    world("remove_user", user="ann")
    assert world("add_user", user="ann") == OK
    world("set_priority", item=1, priority=1)
    assert world("inbox", user="ann")["notices"] == []
    assert world("load", user="ann")["count"] == 0
    assert world("set_role", user="ann", role="member") == {
        "ok": True, "before": "member"}
    assert world("set_limit", user="ann", limit=None) == {
        "ok": True, "before": None}


def test_refused_removal_changes_nothing(world):
    world("watch", item=1, user="ann")
    world("start", item=1)
    assert world("remove_user", user="ann", by="eve") == refused(
        "unknown_user")
    assert assignee(world) == "ann"
    assert world("inbox", user="ann")["notices"] == [
        {"item": 1, "field": "state"}]
    world("close", item=1)
    assert len(world("inbox", user="ann")["notices"]) == 2


@pytest.mark.parametrize("user, code", [
    (" ", "bad_value"), ("x" * 13, "bad_value"), ("eve", "unknown_user")])
def test_refusals(world, user, code):
    assert world("remove_user", user=user) == refused(code)


def test_only_members_may_remove_under_protection(world):
    world("set_role", user="bob", role="guest")
    world("protect", on=True, by="ann")
    assert world("remove_user", user="ann") == refused("not_allowed")
    assert world("remove_user", user="ann", by="bob") == refused(
        "not_allowed")
    assert world("remove_user", user="ann", by="ann") == OK


def test_cannot_be_given_in_bulk(world):
    change = {"do": "remove_user", "user": "ann"}
    assert world("bulk", items=[1], change=change) == refused("bad_value")
