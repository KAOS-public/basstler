import pytest

from commands import answer
from store import Store

DAY = 1440


@pytest.fixture
def store():
    store = Store()
    send(store, "add_room", room="blue", seats=8)
    return store


def send(store, do, **fields):
    return answer(store, {"do": do, **fields})


def series(store, **changes):
    fields = {"room": "blue", "start": 540, "end": 600, "person": "ann",
              "every": 7, "times": 3, **changes}
    return send(store, "book_series", **fields)


def book(store, start, end, person="ann"):
    return send(store, "book", room="blue", start=start, end=end,
                person=person)


def cancel_series(store, number):
    return send(store, "cancel_series", series=number)


def listed(store):
    return send(store, "bookings", room="blue")["bookings"]


def messages(store):
    return send(store, "messages", person="ann")["messages"]


def refused(code):
    return {"ok": False, "error": code}


def cancelled(count):
    return {"ok": True, "cancelled": count}


def test_books_the_same_time_every_so_many_days(store):
    assert series(store, people=2) == {
        "ok": True, "series": 1, "bookings": [1, 2, 3], "minutes": 180}
    assert listed(store) == [
        {"booking": n + 1, "start": 540 + n * 7 * DAY,
         "end": 600 + n * 7 * DAY, "person": "ann", "people": 2}
        for n in range(3)
    ]
    assert [(m["kind"], m["booking"]) for m in messages(store)] == [
        ("booked", 1), ("booked", 2), ("booked", 3)]


def test_minutes_count_all_bookings_of_the_person(store):
    book(store, 0, 10)
    assert series(store, times=1)["minutes"] == 70


def test_people_default_to_one_and_series_are_numbered(store):
    assert series(store)["series"] == 1
    assert series(store, start=600, end=660)["series"] == 2
    assert {entry["people"] for entry in listed(store)} == {1}


@pytest.mark.parametrize("field", ["every", "times", "people"])
@pytest.mark.parametrize("value", [0, -1, 1.5, "2", None])
def test_bad_values_precede_unknown_room(store, field, value):
    reply = series(store, room="none", **{field: value})
    assert reply == refused("bad_value")


def test_bad_times(store):
    assert series(store, end=540) == refused("bad_value")


@pytest.mark.parametrize("changes,code", [
    ({"room": "none"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"end": DAY + 1}, "outside_hours"),
])
def test_refusals_of_book(store, changes, code):
    assert series(store, **changes) == refused(code)
    assert listed(store) == []


def test_refused_series_books_nothing_and_uses_no_numbers(store):
    book(store, 14 * DAY + 540, 14 * DAY + 600, person="bob")
    before = listed(store)
    assert series(store) == refused("taken")
    assert listed(store) == before
    assert messages(store) == []
    reply = series(store, times=2)
    assert (reply["series"], reply["bookings"]) == (1, [2, 3])
    assert len(messages(store)) == 2


def test_earlier_bookings_of_the_series_count(store):
    send(store, "set_gap", room="blue", minutes=1)
    reply = series(store, start=0, end=DAY, every=1, times=2)
    assert reply == refused("taken")
    assert listed(store) == []


def test_error_is_that_of_the_first_refused(store):
    send(store, "set_gap", room="blue", minutes=1)
    book(store, 2 * DAY, 2 * DAY + 10)
    reply = series(store, start=0, end=DAY, every=2, times=2)
    assert reply == refused("taken")


def test_huge_times_stop_at_the_first_refusal(store):
    book(store, DAY + 540, DAY + 600)
    assert series(store, every=1, times=10**12) == refused("taken")


def test_cancel_series_cancels_what_is_left(store):
    series(store)
    book(store, 0, 10)
    send(store, "cancel", booking=2)
    assert cancel_series(store, 1) == cancelled(2)
    assert [entry["booking"] for entry in listed(store)] == [4]
    assert [(m["kind"], m["booking"]) for m in messages(store)[-2:]] == [
        ("cancelled", 1), ("cancelled", 3)]
    assert cancel_series(store, 1) == refused("unknown_series")


def test_moved_booking_stays_in_its_series(store):
    series(store, times=2)
    send(store, "move", booking=1, room="blue", start=0, end=10)
    assert cancel_series(store, 1) == cancelled(2)


def test_series_without_bookings_left_is_unknown(store):
    series(store, times=1)
    send(store, "cancel", booking=1)
    assert cancel_series(store, 1) == refused("unknown_series")


@pytest.mark.parametrize("number", [0, 2, "1", 1.0, [1], None])
def test_unknown_series(store, number):
    series(store)
    book(store, 0, 10)
    assert cancel_series(store, number) == refused("unknown_series")
    assert len(listed(store)) == 4
