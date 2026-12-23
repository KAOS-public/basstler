import pytest

from test_rooms import OK, refused


def rename(run, person="ann", name="anna"):
    return run("rename_person", person=person, name=name)


def book(run, start, person="ann", **fields):
    return run("book", room="blue", start=start, end=start + 60,
               person=person, **fields)


def persons(run):
    return [b["person"] for b in run("bookings", room="blue")["bookings"]]


def messages(run, person):
    return run("messages", person=person)["messages"]


def quota_of(run, person):
    """Read a quota by setting it; only for use at the end of a test."""
    return run("set_quota", person=person, minutes=None)["before"]


def test_bookings_waiting_messages_and_quota_get_the_new_name(blue):
    blue("set_quota", person="ann", minutes=500)
    book(blue, 0)
    book(blue, 0, wait=True)
    assert rename(blue) == OK
    assert persons(blue) == ["anna"]
    assert blue("waiting", room="blue")["waiting"][0]["person"] == "anna"
    assert [m["booking"] for m in messages(blue, "anna")] == [1]
    assert messages(blue, "ann") == []
    assert quota_of(blue, "anna") == 500
    assert quota_of(blue, "ann") is None


def test_it_sends_no_message_and_keeps_confirmations(blue):
    blue("set_confirm", minutes=1000)
    book(blue, 100)
    blue("confirm", booking=1)
    rename(blue)
    blue("now", time=0)
    assert persons(blue) == ["anna"]
    assert [m["kind"] for m in messages(blue, "anna")] == ["booked"]


def test_merged_messages_are_in_the_order_of_sending(blue):
    book(blue, 0, person="anna")
    book(blue, 100)
    book(blue, 200, person="anna")
    blue("cancel", booking=1)
    rename(blue)
    assert [(m["kind"], m["booking"]) for m in messages(blue, "anna")] == [
        ("booked", 1), ("booked", 2), ("booked", 3), ("cancelled", 1)]


@pytest.mark.parametrize("old,new,kept", [
    (100, 200, 200), (100, 0, 0), (100, None, 100), (None, 200, 200),
    (None, None, None),
])
def test_quota_of_the_new_name_stays_if_it_has_one(run, old, new, kept):
    run("set_quota", person="ann", minutes=old)
    run("set_quota", person="anna", minutes=new)
    rename(run)
    assert quota_of(run, "anna") == kept
    assert quota_of(run, "ann") is None


def test_merged_bookings_count_together(blue):
    book(blue, 0)
    book(blue, 100, person="anna")
    blue("set_quota", person="anna", minutes=60)
    assert rename(blue) == OK
    assert persons(blue) == ["anna", "anna"]
    assert book(blue, 200, person="anna") == refused("over_quota")
    blue("set_quota", person="anna", minutes=None)
    assert book(blue, 200, person="anna")["minutes"] == 180
    assert book(blue, 300)["minutes"] == 60


@pytest.mark.parametrize("person,name", [("ann", "ann"), ("nobody", "ann")])
def test_renaming_to_itself_or_an_unknown_person_changes_nothing(
        blue, person, name):
    blue("set_quota", person="ann", minutes=90)
    book(blue, 0)
    assert rename(blue, person, name) == OK
    assert persons(blue) == ["ann"]
    assert len(messages(blue, "ann")) == 1
    assert quota_of(blue, "ann") == 90


def test_started_bookings_are_renamed_too(blue):
    book(blue, 0)
    blue("now", time=30)
    rename(blue)
    assert persons(blue) == ["anna"]


def test_waiting_requests_are_tried_after_a_rename(blue):
    blue("set_quota", person="ann", minutes=60)
    book(blue, 0, person="bob")
    book(blue, 0, wait=True)
    blue("set_quota", person="ann", minutes=0)
    blue("cancel", booking=1)
    assert persons(blue) == []
    blue("set_quota", person="anna", minutes=60)
    rename(blue)
    assert persons(blue) == ["anna"]
    assert [m["kind"] for m in messages(blue, "anna")] == ["booked"]
