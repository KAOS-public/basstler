import pytest


def assignee(send, number):
    return send("show", item=number)["assignee"]


def archive(send, number):
    send("close", item=number)
    send("archive", item=number)


def test_items_are_unassigned_and_journaled_except_archived_ones(send):
    archive(send, 2)
    assert send("remove_user", user=" ann ", by="bob") == {"ok": True}
    assert assignee(send, 1) is None
    assert assignee(send, 2) == "ann"
    assert send("journal", item=1, first=1)["entries"] == [
        {"field": "assignee", "from": "ann", "to": None, "by": "bob"}
    ]
    assert send("load", user="ann") == {"ok": False, "error": "unknown_user"}


def test_new_user_of_the_name_has_nothing_of_the_old_one(send):
    send("set_role", user="ann", role="guest")
    send("set_limit", user="ann", limit=0)
    send("watch", item=1, user="ann")
    send("set_priority", item=1, priority=5)
    send("remove_user", user="ann")
    assert send("add_user", user="ann") == {"ok": True}
    send("set_priority", item=1, priority=1)
    assert send("inbox", user="ann") == {"ok": True, "notices": []}
    assert send("set_role", user="ann", role="member")["before"] == "member"
    assert send("set_limit", user="ann", limit=None)["before"] is None
    assert send("load", user="ann")["count"] == 0


@pytest.mark.parametrize("added_again", [False, True])
def test_unarchiving_leaves_the_item_to_nobody(send, added_again):
    archive(send, 2)
    send("remove_user", user="ann")
    if added_again:
        send("add_user", user="ann")
    assert send("unarchive", item=2) == {"ok": True}
    assert assignee(send, 2) is None
    entries = send("journal", item=2, first=2)["entries"]
    assert [entry["field"] for entry in entries] == ["archived", "assignee"]


def test_unarchiving_keeps_the_new_users_own_item(send):
    send("remove_user", user="ann")
    send("add_user", user="ann")
    send("assign", item=1, user="ann")
    archive(send, 1)
    send("unarchive", item=1)
    assert assignee(send, 1) == "ann"


@pytest.mark.parametrize(
    "fields, code",
    [
        ({"user": "no"}, "unknown_user"),
        ({"user": None}, "unknown_user"),
        ({"user": "ann", "by": "no"}, "unknown_user"),
    ],
)
def test_refused_removal_changes_nothing(send, fields, code):
    send("watch", item=1, user="ann")
    send("set_priority", item=1, priority=5)
    assert send("remove_user", **fields) == {"ok": False, "error": code}
    assert assignee(send, 1) == "ann"
    assert len(send("inbox", user="ann")["notices"]) == 1
    send("set_priority", item=1, priority=1)
    assert len(send("inbox", user="ann")["notices"]) == 2


def test_protection_allows_only_members_also_themselves(send):
    send("set_role", user="bob", role="guest")
    send("protect", on=True, by="ann")
    assert send("remove_user", user="bob", by="bob")["error"] == "not_allowed"
    assert send("remove_user", user="ann", by="ann") == {"ok": True}
    assert send("add_user", user="cy", by="ann")["error"] == "not_allowed"


def test_cannot_be_given_in_bulk(send):
    change = {"do": "remove_user", "user": "ann"}
    assert send("bulk", items=[1], change=change) == {"ok": False, "error": "bad_value"}
