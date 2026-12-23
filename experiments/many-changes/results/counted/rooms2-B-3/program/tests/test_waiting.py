import pytest

from test_rooms import OK, refused
from values import MINUTES_PER_DAY


def book(run, start=540, end=600, person="ann", room="blue", **fields):
    return run("book", room=room, start=start, end=end, person=person,
               **fields)


def wait(run, start=540, end=600, person="bob", **fields):
    return book(run, start, end, person, wait=True, **fields)


def waiting(run, room="blue", **fields):
    return run("waiting", room=room, **fields)


def numbers(run):
    return [w["waiting"] for w in waiting(run)["waiting"]]


def booked(run, room="blue"):
    return [(b["booking"], b["person"])
            for b in run("bookings", room=room)["bookings"]]


def test_taken_booking_waits(blue):
    book(blue)
    assert wait(blue) == {**OK, "waiting": 1}
    assert wait(blue, people=2) == {**OK, "waiting": 2}
    assert waiting(blue) == {**OK, "waiting": [
        {"waiting": n, "start": 540, "end": 600, "person": "bob",
         "people": people} for n, people in [(2, 2), (1, 1)]]}
    assert waiting(blue, first=1)["waiting"][0]["waiting"] == 2
    assert booked(blue) == [(1, "ann")]
    assert blue("messages", person="bob")["messages"] == []


def test_bookable_is_booked_at_once(blue):
    assert wait(blue) == {**OK, "booking": 1, "minutes": 60}
    assert numbers(blue) == []


@pytest.mark.parametrize("value", [False, 1, "true", None])
def test_only_true_waits(blue, value):
    book(blue)
    assert book(blue, wait=value) == refused("taken")


@pytest.mark.parametrize("fields,error", [
    ({"end": 540}, "bad_value"),
    ({"room": "red"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"end": MINUTES_PER_DAY + 1}, "outside_hours"),
    ({"person": "cy"}, "over_quota"),
])
def test_other_errors_refuse(blue, fields, error):
    book(blue)
    blue("set_quota", person="cy", minutes=0)
    assert wait(blue, **fields) == refused(error)
    assert wait(blue) == {**OK, "waiting": 1}


def test_cancel_books_the_waiting_request(blue):
    book(blue)
    wait(blue, people=2)
    assert blue("cancel", booking=1) == OK
    assert booked(blue) == [(2, "bob")]
    assert numbers(blue) == []
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert blue("messages", person="bob")["messages"] == [
        {"kind": "booked", "booking": 2, "room": "blue", "start": 540,
         "end": 600}]


def test_tried_in_order_of_numbers(blue):
    book(blue, 0, 100)
    wait(blue, 0, 60, "bob")
    wait(blue, 30, 90, "cy")
    wait(blue, 60, 100, "dee")
    blue("cancel", booking=1)
    assert booked(blue) == [(2, "bob"), (3, "dee")]
    assert numbers(blue) == [2]


@pytest.mark.parametrize("block,lift", [
    (("set_gap", {"room": "blue", "minutes": 10}),
     ("set_gap", {"room": "blue", "minutes": 0})),
    (("set_hours", {"open": 0, "close": 550}),
     ("set_hours", {"open": 0, "close": 1440})),
    (("set_quota", {"person": "bob", "minutes": 0}),
     ("set_quota", {"person": "bob", "minutes": None})),
])
def test_rule_changes_book_the_waiting(blue, block, lift):
    book(blue, 500, 540)
    wait(blue, 539, 600)  # overlaps, so it waits
    blue(block[0], **block[1])
    blue("move", booking=1, room="blue", start=499, end=539)
    if block[0] == "set_gap":
        assert numbers(blue) == [1]
    assert blue(lift[0], **lift[1])["ok"]
    assert booked(blue) == [(1, "ann"), (2, "bob")]


def test_move_books_and_answer_leaves_it_out(blue):
    book(blue)
    wait(blue, person="ann")
    assert blue("move", booking=1, room="blue", start=700, end=710) == {
        **OK, "minutes": 10}
    assert booked(blue) == [(2, "ann"), (1, "ann")]
    sent = blue("messages", person="ann")["messages"]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("booked", 1), ("moved", 1), ("booked", 2)]


def test_cancel_series_books_the_waiting(blue):
    blue("book_series", room="blue", start=540, end=600, person="ann",
         every=1, times=2)
    wait(blue)
    assert blue("cancel_series", series=1) == {**OK, "cancelled": 2}
    assert booked(blue) == [(3, "bob")]


def test_cancelled_waiting_is_never_booked(blue):
    book(blue)
    wait(blue)
    assert blue("cancel_waiting", waiting=1.0) == OK
    blue("cancel", booking=1)
    assert booked(blue) == []
    assert blue("cancel_waiting", waiting=1) == refused("unknown_waiting")


@pytest.mark.parametrize("number", [0, 2, 1.5, "1", None, [1], {}])
def test_unknown_waiting(blue, number):
    book(blue)
    wait(blue)
    assert blue("cancel_waiting", waiting=number) == refused(
        "unknown_waiting")
    assert numbers(blue) == [1]


def test_waiting_list_errors(blue):
    assert waiting(blue, room="red") == refused("unknown_room")
    assert waiting(blue, room="red", first=0) == refused("bad_value")


def test_waiting_blocks_nothing(blue):
    book(blue, 0, 100)
    wait(blue, 50, 200)
    assert blue("free", room="blue")["free"] == [{"start": 100, "end": 1440}]
    assert book(blue, 100, 200)["booking"] == 2
