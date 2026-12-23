import pytest

from helpers import OK, refused, send
from store import Store

WEEK = 7 * 1440


@pytest.fixture
def store():
    store = Store()
    send(store, "add_room", room="blue", seats=8)
    send(store, "add_room", room="red", seats=8)
    return store


def book(store, start, person="ann", room="blue", **fields):
    return send(store, "book", room=room, start=start, end=start + 60,
                person=person, **fields)


def rename(store, person="ann", name="anna"):
    return send(store, "rename_person", person=person, name=name)


def persons(store, listing, room="blue"):
    return [e["person"] for e in send(store, listing, room=room)[listing]]


def messages(store, person):
    return send(store, "messages", person=person)["messages"]


def numbers_told(store, person):
    return [m["booking"] for m in messages(store, person)]


def quota_of(store, person):
    return send(store, "set_quota", person=person, minutes=None)["before"]


def set_quota(store, person, minutes):
    send(store, "set_quota", person=person, minutes=minutes)


def test_new_name_everywhere_and_old_name_unknown(store):
    book(store, 0)
    book(store, 0, wait=True)
    book(store, 100, person="bob")
    set_quota(store, "ann", 500)
    sent = messages(store, "ann")
    assert rename(store) == OK
    assert persons(store, "bookings") == ["anna", "bob"]
    assert persons(store, "waiting") == ["anna"]
    assert messages(store, "anna") == sent
    assert messages(store, "ann") == []
    assert quota_of(store, "ann") is None
    assert quota_of(store, "anna") == 500


def test_merged_messages_are_in_the_order_of_sending(store):
    book(store, 0)
    book(store, 100, person="anna")
    send(store, "move", booking=1, room="red", start=0, end=60)
    send(store, "cancel", booking=2)
    rename(store)
    assert numbers_told(store, "anna") == [1, 2, 1, 2]


@pytest.mark.parametrize("old, new, kept", [
    (100, 200, 200), (100, None, 100), (None, 200, 200), (0, None, 0),
    (100, 0, 0),
])
def test_quota_of_the_merged_person(store, old, new, kept):
    set_quota(store, "ann", old)
    set_quota(store, "anna", new)
    rename(store)
    assert quota_of(store, "anna") == kept


def test_merged_minutes_count_together(store):
    book(store, 0)
    book(store, 100, person="anna")
    set_quota(store, "anna", 120)
    rename(store)
    assert book(store, 200, person="anna") == refused("over_quota")
    assert book(store, WEEK, person="anna")["minutes"] == 180


def test_renaming_to_the_same_name_changes_nothing(store):
    book(store, 0)
    set_quota(store, "ann", 100)
    assert rename(store, name="ann") == OK
    assert persons(store, "bookings") == ["ann"]
    assert numbers_told(store, "ann") == [1]
    assert quota_of(store, "ann") == 100


def test_renaming_nobody_heard_of_changes_nothing(store):
    book(store, 0, person="anna")
    set_quota(store, "anna", 100)
    assert rename(store, person="zoe") == OK
    assert persons(store, "bookings") == ["anna"]
    assert numbers_told(store, "anna") == [1]
    assert quota_of(store, "anna") == 100


def test_started_bookings_are_renamed_too(store):
    book(store, 0)
    send(store, "now", time=30)
    rename(store)
    assert persons(store, "bookings") == ["anna"]


def test_confirmation_and_series_stay(store):
    send(store, "book_series", room="blue", start=500, end=560, person="ann",
         every=1, times=2)
    send(store, "confirm", booking=1)
    rename(store)
    send(store, "set_confirm", minutes=5000)
    send(store, "now", time=1)
    assert persons(store, "bookings") == ["anna"]
    assert send(store, "cancel_series", series=1)["cancelled"] == 1


def test_waiting_request_is_booked_under_the_new_name(store):
    book(store, 0, person="bob")
    book(store, 0, wait=True)
    rename(store)
    send(store, "cancel", booking=1)
    assert persons(store, "bookings") == ["anna"]
    assert numbers_told(store, "anna") == [2]


def test_waiting_request_is_tried_with_the_merged_quota(store):
    book(store, 0, person="bob")
    book(store, 0, wait=True)
    set_quota(store, "ann", 0)
    send(store, "cancel", booking=1)
    set_quota(store, "anna", 60)
    assert persons(store, "waiting") == ["ann"]
    rename(store)
    assert persons(store, "bookings") == ["anna"]
