import pytest

from test_items import OK, entry, journal, refused, send  # noqa: F401


@pytest.fixture
def protected(send):
    """ann is a member, gus a guest; item 1 exists and protection is on."""
    send("add_user", user="ann")
    send("add_user", user="gus")
    send("set_role", user="gus", role="guest")
    send("create", title="Door")
    assert send("protect", on=True) == OK
    return send


WRITING = [
    ("start", {"item": 1}),
    ("close", {"item": 1}),
    ("reopen", {"item": 1}),
    ("set_priority", {"item": 1, "priority": 1}),
    ("set_estimate", {"item": 1, "hours": 1}),
    ("edit", {"item": 1, "title": "Roof"}),
    ("add_label", {"item": 1, "label": "x"}),
    ("remove_label", {"item": 1, "label": "x"}),
    ("rename_label", {"label": "x", "name": "y"}),
    ("add_user", {"user": "bob"}),
    ("set_role", {"user": "gus", "role": "member"}),
    ("protect", {"on": False}),
    ("assign", {"item": 1, "user": "ann"}),
    ("block", {"item": 1, "blocker": 1}),
    ("unblock", {"item": 1, "blocker": 1}),
    ("set_parent", {"item": 1, "parent": None}),
    ("archive", {"item": 1}),
    ("unarchive", {"item": 1}),
    ("merge", {"item": 1, "into": 2}),
    ("bulk", {"items": [1], "change": {"do": "start"}}),
]


@pytest.mark.parametrize("do, fields", WRITING)
@pytest.mark.parametrize("author", [
    {}, {"by": None}, {"by": "gus"}, {"by": "eve"}, {"by": " "}, {"by": 1},
    {"by": ["ann"]}])
def test_only_members_may_change(protected, do, fields, author):
    before = protected("show", item=1)
    assert protected(do, **fields, **author) == refused("not_allowed")
    assert protected("show", item=1) == before


def test_member_may_change_and_name_is_trimmed(protected):
    assert protected("start", item=1, by=" ann ") == OK
    assert journal(protected) == [entry("state", "open", "doing", "ann")]


@pytest.mark.parametrize("by", ["ann", "gus"])
def test_members_and_guests_may_create(protected, by):
    assert protected("create", title="Roof", by=by) == {**OK, "item": 2}


@pytest.mark.parametrize("author", [{}, {"by": "eve"}])
def test_others_may_not_create(protected, author):
    assert protected("create", title="Roof", **author) == refused(
        "not_allowed")


@pytest.mark.parametrize("do, fields", [
    ("show", {"item": 1}),
    ("list", {}),
    ("search", {}),
    ("load", {"user": "ann"}),
    ("journal", {"item": 1}),
])
@pytest.mark.parametrize("author", [{}, {"by": "gus"}, {"by": "eve"}])
def test_reading_is_open_to_all(protected, do, fields, author):
    assert protected(do, **fields, **author)["ok"]


def test_order_of_errors(protected):
    assert protected("dance") == refused("unknown_command")
    assert protected("set_priority", item=9, priority=9) == refused(
        "not_allowed")


def test_switching_off(protected):
    assert protected("protect", on=False, by="ann") == OK
    assert protected("close", item=1) == OK


def test_set_role_answers_with_the_role_before(send):
    send("add_user", user="ann")
    assert send("set_role", user="ann", role="guest") == {
        **OK, "before": "member"}
    assert send("set_role", user=" ann ", role="member") == {
        **OK, "before": "guest"}


@pytest.mark.parametrize("do, fields, code", [
    ("set_role", {"user": "ann", "role": "boss"}, "bad_value"),
    ("set_role", {"user": "ann", "role": None}, "bad_value"),
    ("set_role", {"user": "eve", "role": "boss"}, "bad_value"),
    ("set_role", {"user": " ", "role": "guest"}, "bad_value"),
    ("set_role", {"user": "eve", "role": "guest"}, "unknown_user"),
    ("protect", {"on": 1}, "bad_value"),
    ("protect", {"on": "true"}, "bad_value"),
    ("create", {"title": "Door", "by": 1}, "bad_value"),
])
def test_refusals(send, do, fields, code):
    send("add_user", user="ann")
    assert send(do, **fields) == refused(code)


def test_journal_names_who_caused_each_entry(send):
    send("create", title="House")
    send("create", title="Roof", parent=1)
    send("close", item=2)
    send("close", item=1)
    send("reopen", item=2, by="eve")
    assert journal(send, 1)[0] == entry("state", "done", "open", "eve")
    assert journal(send, 2)[:2] == [
        entry("state", "done", "open", "eve"),
        entry("state", "open", "done"),
    ]
