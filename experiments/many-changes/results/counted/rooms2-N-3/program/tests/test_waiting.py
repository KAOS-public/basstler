import pytest

from commands import COMMANDS, Command
from helpers import OK, move, refused


def book(send, start=0, end=60, person="ann", **fields):
    request = {"room": "blue", **fields}
    return send("book", start=start, end=end, person=person, **request)


def wait(send, start=0, end=60, person="bob", **fields):
    return book(send, start, end, person, wait=True, **fields)


def waiting(number, start=0, end=60, person="bob", people=1):
    return {"waiting": number, "start": start, "end": end, "person": person,
            "people": people}


def waiting_list(send, room="blue", **fields):
    return send("waiting", room=room, **fields)["waiting"]


def booked(send, room="blue"):
    found = send("bookings", room=room)["bookings"]
    return [(b["booking"], b["start"], b["person"]) for b in found]


def test_taken_booking_waits_and_numbers_go_on(blue):
    book(blue)
    assert wait(blue) == {**OK, "waiting": 1}
    assert wait(blue, 30, 90, "cy", people=3) == {**OK, "waiting": 2}
    assert waiting_list(blue) == [waiting(2, 30, 90, "cy", 3), waiting(1)]
    assert waiting_list(blue, first=1) == [waiting(2, 30, 90, "cy", 3)]
    assert booked(blue) == [(1, 0, "ann")]
    assert blue("messages", person="bob")["messages"] == []


def test_free_time_is_booked_at_once_despite_wait(blue):
    assert wait(blue) == {**OK, "booking": 1, "minutes": 60}
    assert waiting_list(blue) == []


@pytest.mark.parametrize("fields", [{}, {"wait": False}])
def test_without_wait_it_is_taken(blue, fields):
    book(blue)
    assert book(blue, **fields) == refused("taken")
    assert waiting_list(blue) == []


@pytest.mark.parametrize("changes, error", [
    ({"end": 0}, "bad_value"),
    ({"room": "green"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"end": 2000}, "outside_hours"),
    ({"person": "ann"}, "over_quota"),
])
def test_other_errors_still_refuse(blue, changes, error):
    book(blue)
    blue("set_quota", person="ann", minutes=60)
    assert wait(blue, **changes) == refused(error)
    assert waiting_list(blue) == []


def test_cancel_books_the_waiting_request_with_next_number(blue):
    book(blue)
    wait(blue)
    assert blue("cancel", booking=1) == OK
    assert booked(blue) == [(2, 0, "bob")]
    assert waiting_list(blue) == []
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert blue("messages", person="bob")["messages"] == [
        {"kind": "booked", "booking": 2, "room": "blue", "start": 0,
         "end": 60}
    ]


def test_tried_by_number_and_the_rest_keep_waiting(blue):
    book(blue, 0, 120)
    wait(blue, 0, 60, "bob")
    wait(blue, 30, 90, "cy")
    wait(blue, 60, 120, "dee")
    blue("cancel", booking=1)
    assert booked(blue) == [(2, 0, "bob"), (3, 60, "dee")]
    assert waiting_list(blue) == [waiting(2, 30, 90, "cy")]


def test_answer_does_not_count_what_gets_booked(blue):
    book(blue)
    wait(blue, person="ann")
    assert move(blue, 100, 160) == {**OK, "minutes": 60}
    assert booked(blue) == [(2, 0, "ann"), (1, 100, "ann")]


def test_waits_until_all_rules_allow_it(blue):
    book(blue)
    wait(blue)
    blue("set_quota", person="bob", minutes=0)
    blue("cancel", booking=1)
    assert waiting_list(blue) == [waiting(1)]
    blue("set_quota", person="bob", minutes=None)
    assert booked(blue) == [(2, 0, "bob")]


def test_also_tried_after_a_command_added_later(blue, monkeypatch):
    def widen(store, request):
        store.set_gap("blue", 0)
        return {}

    monkeypatch.setitem(COMMANDS, "widen", Command(widen))
    blue("set_gap", room="blue", minutes=10)
    book(blue)
    wait(blue, 60, 120)
    blue("widen")
    assert booked(blue) == [(1, 0, "ann"), (2, 60, "bob")]


def test_cancel_waiting_ends_a_request(blue):
    book(blue)
    wait(blue)
    assert blue("cancel_waiting", waiting=1) == OK
    blue("cancel", booking=1)
    assert booked(blue) == []
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")


@pytest.mark.parametrize("number", [0, 2, 1.0, "1", None])
def test_unknown_waiting(blue, number):
    book(blue)
    wait(blue)
    assert blue("cancel_waiting", waiting=number) == refused("unknown_waiting")
    assert waiting_list(blue) == [waiting(1)]


def test_waiting_of_unknown_room(send):
    assert send("waiting", room="blue") == refused("unknown_room")
