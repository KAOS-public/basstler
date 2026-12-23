"""Waiting for a taken time."""
import pytest

from conftest import move, refused


def book(send, start=540, end=600, person="ann", **fields):
    fields = {"room": "blue", **fields}
    return send("book", start=start, end=end, person=person, **fields)


def wait(send, start=540, end=600, person="ann", **fields):
    return book(send, start, end, person, wait=True, **fields)


def waiting(send, room="blue", **fields):
    return send("waiting", room=room, **fields)["waiting"]


def persons(send):
    return [b["person"] for b in send("bookings", room="blue")["bookings"]]


@pytest.fixture
def held(blue):
    """Room blue with booking 1 of bo from 540 to 600."""
    book(blue, person="bo")
    return blue


def test_taken_becomes_a_waiting_request(held):
    assert wait(held, 540.0, 600.0) == {"ok": True, "waiting": 1}
    assert wait(held, person="cy", people=2) == {"ok": True, "waiting": 2}
    found = waiting(held)
    assert found == [
        {"waiting": 2, "start": 540, "end": 600, "person": "cy", "people": 2},
        {"waiting": 1, "start": 540, "end": 600, "person": "ann", "people": 1}]
    assert repr(found[1]["start"]) == "540"
    assert waiting(held, first=1) == found[:1]
    assert persons(held) == ["bo"]
    assert held("messages", person="ann")["messages"] == []


def test_free_time_is_booked_at_once(blue):
    assert wait(blue) == {"ok": True, "booking": 1, "minutes": 60}


@pytest.mark.parametrize("value", [False, None, 1, "true"])
def test_only_true_waits(held, value):
    assert book(held, wait=value) == refused("taken")


@pytest.mark.parametrize("fields, error", [
    ({"end": 540}, "bad_value"),
    ({"room": "no"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"end": 1441}, "outside_hours"),
])
def test_other_errors_refuse(held, fields, error):
    assert wait(held, **fields) == refused(error)
    assert waiting(held) == []


def test_over_quota_comes_before_waiting(held):
    held("set_quota", person="ann", minutes=0)
    assert wait(held) == refused("over_quota")
    assert waiting(held) == []


def test_cancel_books_the_lowest_number_first(held):
    wait(held)
    wait(held, person="cy")
    assert held("cancel", booking=1) == {"ok": True}
    assert persons(held) == ["ann"]
    assert [w["waiting"] for w in waiting(held)] == [2]
    assert held("messages", person="ann")["messages"] == [
        {"kind": "booked", "booking": 2, "room": "blue",
         "start": 540, "end": 600}]
    assert held("cancel_waiting", waiting=1) == refused("unknown_waiting")


def test_all_that_fit_are_booked(held):
    wait(held, 540, 570)
    wait(held, 570, 600, "cy")
    held("cancel", booking=1)
    assert persons(held) == ["ann", "cy"]


def test_move_books_and_counts_minutes_before(held):
    wait(held, person="bo")
    assert move(held, 700, 760) == {"ok": True, "minutes": 60}
    assert persons(held) == ["bo", "bo"]


def test_series_cancel_and_hours(blue):
    blue("book_series", room="blue", start=540, end=600, person="bo",
         every=1, times=2)
    wait(blue)
    blue("set_hours", open=0, close=500)
    blue("cancel_series", series=1)
    assert len(waiting(blue)) == 1
    blue("set_hours", open=0, close=1440)
    assert persons(blue) == ["ann"]


def test_a_smaller_gap_books(held):
    held("set_gap", room="blue", minutes=10)
    wait(held, 600, 610)
    assert persons(held) == ["bo"]
    held("set_gap", room="blue", minutes=0)
    assert persons(held) == ["bo", "ann"]


def test_quota_keeps_a_request_waiting(held):
    wait(held)
    held("set_quota", person="ann", minutes=0)
    held("cancel", booking=1)
    assert persons(held) == []
    held("set_quota", person="ann", minutes=None)
    assert persons(held) == ["ann"]


def test_refused_command_tries_nothing(held, monkeypatch):
    from hotel import Hotel
    tried = []
    monkeypatch.setattr(Hotel, "try_waiting", lambda self: tried.append(1))
    held("cancel", booking=9)
    assert tried == []
    held("rooms")
    assert tried == [1]


def test_cancel_waiting(held):
    wait(held)
    assert held("cancel_waiting", waiting=1.0) == {"ok": True}
    assert waiting(held) == []
    held("cancel", booking=1)
    assert persons(held) == []
    book(held)
    assert wait(held)["waiting"] == 2


@pytest.mark.parametrize("number", [2, 0, "1", None, 1.5, [1]])
def test_unknown_waiting(held, number):
    wait(held)
    assert held("cancel_waiting", waiting=number) == refused("unknown_waiting")


def test_waiting_errors(blue):
    assert blue("waiting", room="no") == refused("unknown_room")
    assert blue("waiting", room="no", first=0) == refused("bad_value")
