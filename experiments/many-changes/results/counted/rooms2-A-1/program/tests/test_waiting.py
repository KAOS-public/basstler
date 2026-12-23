import pytest

import commands
from test_rooms import OK, refused


@pytest.fixture
def rooms(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=4)


@pytest.fixture
def taken(send, rooms):
    book(send, person="bob")


def book(send, start=540, end=600, person="ann", room="blue", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def wait(send, start=540, end=600, **fields):
    return book(send, start, end, wait=True, **fields)


def waits(number):
    return {"ok": True, "waiting": number}


def waiting(send, room="blue", **fields):
    return send("waiting", room=room, **fields)["waiting"]


def entry(number, start=540, end=600, person="ann", people=1):
    return {"waiting": number, "start": start, "end": end, "person": person,
            "people": people}


def booked(send, room="blue"):
    return [(b["booking"], b["person"])
            for b in send("bookings", room=room)["bookings"]]


def test_free_room_is_booked_at_once(send, rooms):
    assert wait(send) == {"ok": True, "booking": 1, "minutes": 60}
    assert waiting(send) == []


def test_taken_room_is_waited_for(send, taken):
    assert wait(send) == waits(1)
    assert wait(send, people=2) == waits(2)
    assert waiting(send) == [entry(1), entry(2, people=2)]
    assert waiting(send, first=1) == [entry(1)]
    assert waiting(send, "red") == []
    assert booked(send) == [(1, "bob")]
    assert send("messages", person="ann")["messages"] == []


def test_without_wait_it_is_refused(send, taken):
    assert book(send) == refused("taken")
    assert book(send, wait=False) == refused("taken")
    assert waiting(send) == []


@pytest.mark.parametrize("value", [1, 0, "true", None])
def test_wait_has_to_be_true_or_false(send, rooms, value):
    assert book(send, room="none", wait=value) == refused("bad_value")


@pytest.mark.parametrize("fields,error", [
    ({"end": 540}, "bad_value"),
    ({"room": "none"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"start": 0, "end": 60}, "outside_hours"),
    ({}, "over_quota"),
])
def test_other_errors_refuse_as_before(send, taken, fields, error):
    send("set_hours", open=480, close=1080)
    send("set_quota", person="ann", minutes=0)
    assert wait(send, **fields) == refused(error)
    assert waiting(send) == []


def test_unknown_room_of_the_list(send):
    assert send("waiting", room="none") == refused("unknown_room")


def test_cancel_frees_the_room_for_the_first_one(send, taken):
    wait(send)
    wait(send, person="cid")
    assert send("cancel", booking=1) == OK
    assert booked(send) == [(2, "ann")]
    assert waiting(send) == [entry(2, person="cid")]
    assert [(m["kind"], m["booking"])
            for m in send("messages", person="ann")["messages"]] == [
        ("booked", 2)]


def test_later_one_is_booked_if_earlier_cannot(send, taken):
    wait(send, 540, 660)
    wait(send, person="cid")
    send("set_quota", person="ann", minutes=60)
    send("cancel", booking=1)
    assert booked(send) == [(2, "cid")]
    assert waiting(send) == [entry(1, end=660)]


def test_lifted_quota_lets_it_be_booked(send, taken):
    send("set_quota", person="ann", minutes=60)
    wait(send)
    book(send, 0, 60, room="red")  # the quota of ann is now used up
    send("cancel", booking=1)
    assert booked(send) == []
    send("set_quota", person="ann", minutes=None)
    assert booked(send) == [(3, "ann")]


def test_the_answer_does_not_mention_it(send, taken):
    wait(send)
    moved = send("move", booking=1, room="blue", start=600, end=660)
    assert moved == {"ok": True, "minutes": 60}
    assert booked(send) == [(2, "ann"), (1, "bob")]


def test_command_added_later_is_followed_too(send, taken, monkeypatch):
    wait(send)

    def forget_bookings(store, command):
        store.cancel(1)
        return {}

    monkeypatch.setitem(commands.CHANGING, "forget", forget_bookings)
    assert send("forget") == OK
    assert booked(send) == [(2, "ann")]


def test_refused_command_tries_nothing(send, taken):
    wait(send)
    send.store.cancel(1)
    assert send("cancel", booking=9) == refused("unknown_booking")
    assert waiting_numbers(send.store) == [1]
    # A reading command is accepted: it answers first, then they are tried.
    assert waiting(send) == [entry(1)]
    assert waiting_numbers(send.store) == []


def waiting_numbers(store):
    return [number for number, _ in store.waiting_in("blue")]


def test_cancel_waiting(send, taken):
    wait(send)
    assert send("cancel_waiting", waiting=1) == OK
    assert waiting(send) == []
    send("cancel", booking=1)
    assert booked(send) == []
    assert send("cancel_waiting", waiting=1) == refused("unknown_waiting")


def test_booked_request_has_ended_and_numbers_go_on(send, taken):
    wait(send)
    send("cancel", booking=1)
    assert send("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert wait(send) == waits(2)


@pytest.mark.parametrize("number", [2, 0, True, 1.0, "1", None, [1]])
def test_unknown_waiting(send, taken, number):
    wait(send)
    assert send("cancel_waiting", waiting=number) == refused("unknown_waiting")
    assert waiting(send) == [entry(1)]
