import pytest
from conftest import OK, refused


@pytest.fixture
def blue(send):
    send("add_room", room="blue", seats=8)
    send("add_room", room="red", seats=8)


def book(send, start=600, end=660, room="blue", person="ann", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def need(send, minutes=120):
    return send("set_confirm", minutes=minutes)


def now(send, time):
    return send("now", time=time)


def booked(send, room="blue"):
    return [b["booking"] for b in send("bookings", room=room)["bookings"]]


def kinds(send, person="ann"):
    return [(m["kind"], m["booking"])
            for m in send("messages", person=person)["messages"]]


def test_set_confirm_answers_the_value_before(send):
    assert need(send, 120) == {"ok": True, "before": None}
    assert need(send, 1.0) == {"ok": True, "before": 120}
    assert need(send, None) == {"ok": True, "before": 1}
    assert need(send, None) == {"ok": True, "before": None}


@pytest.mark.parametrize("value", [0, -1, 1.5, "60", True, [60]])
def test_bad_minutes(send, value):
    assert need(send, value) == refused("bad_value")


def test_minutes_left_out(send):
    assert send("set_confirm") == refused("bad_value")


def test_confirm_twice_without_message(send, blue):
    book(send)
    assert send("confirm", booking=1) == OK
    assert send("confirm", booking=1.0) == OK
    assert kinds(send) == [("booked", 1)]


@pytest.mark.parametrize("number", [2, "1", None, [1]])
def test_unknown_booking(send, blue, number):
    book(send)
    assert send("confirm", booking=number) == refused("unknown_booking")


def test_started_booking_cannot_be_confirmed(send, blue):
    book(send)
    now(send, 600)
    assert send("confirm", booking=1) == OK
    now(send, 601)
    assert send("confirm", booking=1) == refused("past")


@pytest.mark.parametrize("time, kept", [
    (480, True), (481, False), (600, False), (601, True)])
def test_now_cancels_what_is_due(send, blue, time, kept):
    need(send)
    book(send)
    assert now(send, time) == OK
    assert booked(send) == ([1] if kept else [])
    assert (("cancelled", 1) in kinds(send)) is not kept


def test_confirmed_booking_stays(send, blue):
    need(send)
    book(send)
    send("confirm", booking=1)
    now(send, 600)
    assert booked(send) == [1]


def test_only_now_cancels(send, blue):
    book(send, 60, 120)
    need(send)
    book(send, 0, 60)
    assert booked(send) == [2, 1]
    now(send, 0)
    assert booked(send) == []


def test_nothing_is_cancelled_once_unset(send, blue):
    need(send)
    book(send)
    need(send, None)
    now(send, 600)
    assert booked(send) == [1]


@pytest.mark.parametrize("command, fields", [
    ("move", {"booking": 1, "room": "red", "start": 600, "end": 660}),
    ("move", {"booking": 1, "room": "blue", "start": 610, "end": 660}),
    ("move", {"booking": 1, "room": "blue", "start": 600, "end": 650}),
    ("swap", {"first": 1, "second": 2})])
def test_new_place_must_be_confirmed_again(send, blue, command, fields):
    need(send, 1000)
    book(send)
    book(send, 900, 960, room="red")
    send("confirm", booking=1)
    send("confirm", booking=2)
    assert send(command, **fields)["ok"]
    now(send, 0)
    assert 1 not in booked(send) + booked(send, "red")


def test_move_to_the_same_place_keeps_the_confirmation(send, blue):
    need(send)
    book(send)
    send("confirm", booking=1)
    send("move", booking=1, room="blue", start=600, end=660)
    now(send, 600)
    assert booked(send) == [1]


def test_cancelled_time_goes_to_a_waiting_request(send, blue):
    need(send)
    book(send)
    book(send, person="bo", wait=True)
    now(send, 500)
    assert booked(send) == [2]
    assert kinds(send, "bo") == [("booked", 2)]
    now(send, 500)
    assert booked(send) == []


def test_each_booking_of_a_series_is_confirmed_alone(send, blue):
    need(send, 2000)
    send("book_series", room="blue", start=600, end=660, person="ann",
         every=1, times=2)
    send("confirm", booking=2)
    now(send, 0)
    assert booked(send) == [2]
