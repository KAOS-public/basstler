"""Requirement 20: renaming persons."""

import pytest

from test_confirm import confirm, set_confirm
from test_quota import before, book, listed, set_quota
from test_rooms import OK, refused
from test_waiting import entry, wait, waiting


@pytest.fixture
def rooms(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=4)


def rename(send, person="ann", name="anna"):
    return send("rename_person", person=person, name=name)


def persons(send, room="blue"):
    return [b["person"] for b in listed(send, room)]


def messages(send, person):
    return [(m["kind"], m["booking"])
            for m in send("messages", person=person)["messages"]]


def quota_of(send, person):
    """The quota of the person, which is lifted by asking."""
    return set_quota(send, None, person)["before"]["minutes"]


def test_new_name_everywhere(send, rooms):
    set_quota(send, 300)
    book(send, 0, 60)
    book(send, 0, 60, person="bob", room="red")
    wait(send, 0, 60)
    assert rename(send) == OK
    assert persons(send) == ["anna"]
    assert persons(send, "red") == ["bob"]
    assert waiting(send) == [entry(1, 0, 60, person="anna")]
    assert messages(send, "anna") == [("booked", 1)]
    assert messages(send, "ann") == []
    assert quota_of(send, "anna") == 300
    assert quota_of(send, "ann") is None


def test_past_bookings_are_renamed_too(send, rooms):
    book(send, 0, 60)
    send("now", time=500)
    rename(send)
    assert persons(send) == ["anna"]


def test_two_become_one_with_messages_in_order_of_sending(send, rooms):
    book(send, 0, 60)
    book(send, 60, 120, person="anna")
    send("cancel", booking=1)
    send("cancel", booking=2)
    assert rename(send) == OK
    assert messages(send, "anna") == [
        ("booked", 1), ("booked", 2), ("cancelled", 1), ("cancelled", 2)]


@pytest.mark.parametrize("old,new,kept", [
    (100, 200, 200), (200, 100, 100), (100, 0, 0), (100, None, 100),
    (None, 200, 200), (None, None, None),
])
def test_quota_of_two_who_become_one(send, old, new, kept):
    set_quota(send, old)
    set_quota(send, new, "anna")
    rename(send)
    assert quota_of(send, "anna") == kept
    assert quota_of(send, "ann") is None


def test_bookings_of_both_count_for_the_quota(send, rooms):
    set_quota(send, 120, "anna")
    book(send, 0, 60)
    book(send, 60, 120, person="anna")
    rename(send)
    assert book(send, 200, 201, person="anna") == refused("over_quota")


def test_same_name_changes_nothing(send, rooms):
    set_quota(send, 60)
    book(send, 0, 60)
    assert rename(send, name="ann") == OK
    assert persons(send) == ["ann"]
    assert messages(send, "ann") == [("booked", 1)]
    assert set_quota(send, 1) == before(60)


def test_unknown_person_changes_nothing(send, rooms):
    set_quota(send, 60, "anna")
    book(send, 0, 60, person="anna")
    assert rename(send) == OK
    assert persons(send) == ["anna"]
    assert quota_of(send, "anna") == 60


@pytest.mark.parametrize("person", [["ann", "bob"], {"name": "ann"}])
def test_person_that_does_not_hash(send, rooms, person):
    set_quota(send, 60, person)
    book(send, 0, 60, person=person)
    rename(send, person=person)
    rename(send, person="anna", name=person)
    assert persons(send) == [person]
    assert messages(send, person) == [("booked", 1)]
    assert set_quota(send, 1, person) == before(60)


def test_confirmed_booking_stays_confirmed(send, rooms):
    set_confirm(send, 120)
    book(send, 600, 660)
    confirm(send)
    rename(send)
    send("now", time=600)
    assert persons(send) == ["anna"]


def test_series_stays_a_series(send, rooms):
    send("book_series", room="blue", start=0, end=60, person="ann", every=1,
         times=2)
    rename(send)
    assert send("cancel_series", series=1) == {"ok": True, "cancelled": 2}
    assert messages(send, "anna")[-2:] == [("cancelled", 1), ("cancelled", 2)]


def test_waiting_one_is_booked_if_the_quota_now_allows_it(send, rooms):
    book(send, 0, 60, person="bob")
    set_quota(send, 60)
    wait(send, 0, 60)
    set_quota(send, 0)
    send("cancel", booking=1)
    assert persons(send) == []
    set_quota(send, 60, "anna")
    rename(send)
    assert persons(send) == ["anna"]
    assert messages(send, "anna") == [("booked", 2)]
