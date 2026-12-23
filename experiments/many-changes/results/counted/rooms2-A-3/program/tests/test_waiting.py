import pytest
from conftest import OK, refused

import commands


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=8)
    book(send)


def book(send, start=540, end=600, person="bo", room="blue", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def wait(send, start=540, end=600, person="ann", **fields):
    return book(send, start, end, person, wait=True, **fields)


def waiting(send, room="blue", **fields):
    return send("waiting", room=room, **fields)["waiting"]


def numbers(send, room="blue"):
    return [w["waiting"] for w in waiting(send, room)]


def booked(send, room="blue"):
    return [(b["booking"], b["person"])
            for b in send("bookings", room=room)["bookings"]]


def test_taken_booking_waits_and_is_listed(send, blue):
    assert wait(send) == {"ok": True, "waiting": 1}
    assert wait(send, 570, 630, person=["cy"], people=2.0) == {
        "ok": True, "waiting": 2}
    assert waiting(send) == [
        {"waiting": 1, "start": 540, "end": 600, "person": "ann",
         "people": 1},
        {"waiting": 2, "start": 570, "end": 630, "person": ["cy"],
         "people": 2}]
    assert waiting(send, first=1) == waiting(send)[:1]
    assert waiting(send, "red") == []
    assert booked(send) == [(1, "bo")]
    assert send("messages", person="ann")["messages"] == []


def test_free_room_is_booked_at_once(send, blue):
    assert wait(send, 600, 660) == {
        "ok": True, "booking": 2, "minutes": 60}
    assert waiting(send) == []


@pytest.mark.parametrize("value", [False, 1, "true", None])
def test_only_true_waits(send, blue, value):
    assert book(send, wait=value) == refused("taken")
    assert waiting(send) == []


@pytest.mark.parametrize("fields, error", [
    ({"end": 540}, "bad_value"),
    ({"room": "green"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"start": 1400, "end": 1500}, "outside_hours")])
def test_other_errors_refuse_as_before(send, blue, fields, error):
    assert wait(send, **fields) == refused(error)
    assert waiting(send) == []


def test_over_quota_comes_before_waiting(send, blue):
    send("set_quota", person="ann", minutes=59)
    assert wait(send) == refused("over_quota")
    assert waiting(send) == []


def test_waiting_of_unknown_room(send):
    assert send("waiting", room="green") == refused("unknown_room")


def test_cancel_books_the_lowest_number_that_fits(send, blue):
    wait(send, person="ann")
    wait(send, person="cy")
    assert send("cancel", booking=1) == OK
    assert booked(send) == [(2, "ann")]
    assert numbers(send) == [2]
    assert [(m["kind"], m["booking"])
            for m in send("messages", person="ann")["messages"]] == [
        ("booked", 2)]


def test_one_change_can_book_several(send, blue):
    wait(send, 540, 570)
    wait(send, 570, 600, person="cy")
    send("move", booking=1, room="red", start=540, end=600)
    assert booked(send) == [(2, "ann"), (3, "cy")]
    assert waiting(send) == []


@pytest.mark.parametrize("block, unblock", [
    (("set_gap", {"room": "blue", "minutes": 10}),
     ("set_gap", {"room": "blue", "minutes": 0})),
    (("set_hours", {"open": 0, "close": 600}),
     ("set_hours", {"open": 0, "close": 1440})),
    (("set_quota", {"person": "ann", "minutes": 0}),
     ("set_quota", {"person": "ann", "minutes": None}))])
def test_all_rules_hold_for_waiting_requests(send, blue, block, unblock):
    wait(send, 600, 660, room="red", person="bo")  # booked at once
    book(send, 660, 700)  # a neighbour, for the gap
    wait(send, 540, 660)
    send(block[0], **block[1])
    send("cancel", booking=1)
    assert booked(send) == [(3, "bo")] and numbers(send) == [1]
    send(unblock[0], **unblock[1])
    assert booked(send) == [(4, "ann"), (3, "bo")]


def test_command_added_later_is_followed_by_a_try(send, blue, monkeypatch):
    def clear(store, command):
        store.cancel(1)
        return {}

    monkeypatch.setitem(commands.CHANGING, "clear", clear)
    wait(send)
    assert send("clear") == OK
    assert booked(send) == [(2, "ann")]


def test_cancel_waiting(send, blue):
    wait(send)
    wait(send)
    assert send("cancel_waiting", waiting=1.0) == OK
    assert numbers(send) == [2]
    assert send("cancel_waiting", waiting=1) == refused("unknown_waiting")
    send("cancel", booking=1)
    assert send("cancel_waiting", waiting=2) == refused("unknown_waiting")
    assert booked(send) == [(2, "ann")]


@pytest.mark.parametrize("number", [2, 0, "1", None, True, [1], {}, 1.5])
def test_unknown_waiting(send, blue, number):
    wait(send)
    assert send("cancel_waiting", waiting=number) == refused(
        "unknown_waiting")
    assert numbers(send) == [1]
