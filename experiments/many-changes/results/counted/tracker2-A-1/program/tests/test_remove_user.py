import pytest

from test_items import change, refused

OK = {"ok": True}


@pytest.fixture
def team(send):
    """A program with the users ann and bob and two items assigned to ann."""
    send("add_user", user="ann")
    send("add_user", user="bob")
    for number, title in enumerate("AB", start=1):
        send("create", title=title)
        send("assign", item=number, user="ann")
    return send


def assignee(send, item):
    return send("show", item=item)["assignee"]


def archive(send, item):
    send("close", item=item)
    assert send("archive", item=item) == OK


def test_the_items_are_assigned_to_nobody(team):
    team("start", item=1)
    assert team("remove_user", user=" ann ", by="bob") == OK
    assert [assignee(team, 1), assignee(team, 2)] == [None, None]
    entry = team("journal", item=1)["entries"][0]
    assert entry == change("assignee", "ann", None, by="bob")
    assert team("load", user="ann") == refused("unknown_user")


def test_items_of_others_stay(team):
    team("assign", item=2, user="bob")
    team("remove_user", user="ann")
    assert assignee(team, 2) == "bob"


def test_archived_items_stay_as_they_are(team):
    archive(team, 1)
    before = team("show", item=1), team("journal", item=1)
    assert team("remove_user", user="ann") == OK
    assert (team("show", item=1), team("journal", item=1)) == before


@pytest.mark.parametrize("new_ann", [False, True])
@pytest.mark.parametrize("in_bulk", [False, True])
def test_unarchiving_gives_nothing_to_the_name(team, new_ann, in_bulk):
    archive(team, 1)
    team("remove_user", user="ann")
    if new_ann:
        team("add_user", user="ann")
    if in_bulk:
        assert team("bulk", items=[1], change={"do": "unarchive"}) == OK
    else:
        assert team("unarchive", item=1) == OK
    assert assignee(team, 1) is None


def test_a_refused_bulk_unarchive_keeps_what_was_noted(team):
    archive(team, 1)
    team("remove_user", user="ann")
    answer = team("bulk", items=[1, 9], change={"do": "unarchive"})
    assert answer == {**refused("unknown_item"), "item": 9}
    assert assignee(team, 1) == "ann"
    team("unarchive", item=1)
    assert assignee(team, 1) is None


def test_a_later_assignment_survives_unarchiving_again(team):
    archive(team, 1)
    team("remove_user", user="ann")
    team("unarchive", item=1)
    team("assign", item=1, user="bob")
    team("archive", item=1)
    team("unarchive", item=1)
    assert assignee(team, 1) == "bob"


def test_a_new_user_has_nothing_of_the_old_one(team):
    team("set_role", user="ann", role="guest")
    team("set_limit", user="ann", limit=0)
    team("watch", item=1, user="ann")
    team("watch", item=1, user="bob")
    team("set_priority", item=1, priority=5)
    team("remove_user", user="ann")
    assert team("add_user", user="ann") == OK
    assert team("inbox", user="ann") == {"ok": True, "notices": []}
    assert team("set_limit", user="ann", limit=None) == {"ok": True, "before": None}
    assert team("set_role", user="ann", role="member") == {
        "ok": True,
        "before": "member",
    }
    team("start", item=1)
    assert team("inbox", user="ann")["notices"] == []
    assert team("inbox", user="bob")["notices"][0] == {"item": 1, "field": "state"}


def test_the_removed_user_is_not_told_of_the_removal(team):
    team("watch", item=1, user="ann")
    team("remove_user", user="ann")
    team("add_user", user="ann")
    assert team("inbox", user="ann")["notices"] == []


@pytest.mark.parametrize(
    "fields, error",
    [({}, "bad_value"), ({"user": " "}, "bad_value"), ({"user": "eve"}, "unknown_user")],
)
def test_remove_user_refuses(team, fields, error):
    assert team("remove_user", **fields) == refused(error)


def test_guests_may_not_remove_users(team):
    team("set_role", user="bob", role="guest")
    team("protect", on=True)
    assert team("remove_user", user="ann", by="bob") == refused("not_allowed")
    assert team("remove_user", user="ann", by="ann") == OK


def test_bulk_cannot_remove_users(team):
    change_ = {"do": "remove_user", "user": "ann"}
    assert team("bulk", items=[1], change=change_) == refused("bad_value")
