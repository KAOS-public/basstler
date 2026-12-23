import pytest

from helpers import OK, book, refused


def wait(run, start, end, person="bob", **fields):
    request = {"room": "blue", "start": start, "end": end, "person": person,
               "wait": True}
    return run("book", **{**request, **fields})


def waiting(run, room="blue"):
    return run("waiting", room=room)["waiting"]


def booked(run, room="blue"):
    return [(b["booking"], b["person"])
            for b in run("bookings", room=room)["bookings"]]


def test_taken_booking_waits_and_is_listed(run):
    book(run, 540, 600)
    assert wait(run, 540, 600) == {"ok": True, "waiting": 1}
    assert wait(run, 550, 560, person="cy", people=2) == {
        "ok": True, "waiting": 2}
    assert waiting(run) == [
        {"waiting": 1, "start": 540, "end": 600, "person": "bob",
         "people": 1},
        {"waiting": 2, "start": 550, "end": 560, "person": "cy", "people": 2}]
    assert run("messages", person="bob")["messages"] == []
    assert run("free", room="blue", day=0)["free"][0] == {
        "start": 0, "end": 540}


def test_free_time_is_booked_at_once(run):
    assert wait(run, 0, 10) == {"ok": True, "booking": 1}
    assert waiting(run) == []


@pytest.mark.parametrize("value", [False, None, "true", 1])
def test_only_true_waits(run, value):
    book(run, 0, 10)
    assert wait(run, 0, 10, wait=value) == refused("taken")
    assert waiting(run) == []


@pytest.mark.parametrize("changes,code", [
    ({"end": 0}, "bad_value"),
    ({"room": "red"}, "unknown_room"),
    ({"people": 9}, "too_small"),
    ({"end": 2000}, "outside_hours"),
    ({"person": "cy"}, "over_quota"),
])
def test_other_errors_still_refuse(run, changes, code):
    book(run, 0, 10)
    run("set_quota", person="cy", minutes=5)
    request = {"room": "blue", "start": 0, "end": 10, "person": "bob",
               "wait": True}
    assert run("book", **{**request, **changes}) == refused(code)
    assert waiting(run) == []


def test_cancel_books_the_first_that_fits(run):
    book(run, 0, 100)
    wait(run, 0, 60)
    wait(run, 30, 90, person="cy")
    wait(run, 60, 100, person="dee")
    assert run("cancel", booking=1) == OK
    assert booked(run) == [(2, "bob"), (3, "dee")]
    assert [w["waiting"] for w in waiting(run)] == [2]
    assert run("messages", person="bob")["messages"] == [
        {"kind": "booked", "booking": 2, "room": "blue", "start": 0,
         "end": 60}]


@pytest.mark.parametrize("command,fields", [
    ("move", {"booking": 1, "room": "blue", "start": 200, "end": 300}),
    ("cancel_series", {"series": 1}),
    ("set_gap", {"room": "blue", "minutes": 0}),
])
def test_commands_that_make_room(run, command, fields):
    run("book_series", room="blue", start=0, end=100, person="ann",
        every=1, times=1)
    run("set_gap", room="blue", minutes=10)
    start = 105 if command == "set_gap" else 0
    assert wait(run, start, start + 50) == {"ok": True, "waiting": 1}
    assert run(command, **fields)["ok"]
    assert (2, "bob") in booked(run)
    assert waiting(run) == []


def test_waits_while_hours_or_quota_forbid_it(run):
    book(run, 100, 200)
    wait(run, 100, 200)
    run("set_hours", open=300, close=400)
    run("cancel", booking=1)
    assert len(waiting(run)) == 1
    run("set_quota", person="bob", minutes=0)
    run("set_hours", open=0, close=1440)
    assert len(waiting(run)) == 1
    run("set_quota", person="bob", minutes=None)
    assert booked(run) == [(2, "bob")]


def test_cancel_waiting(run):
    book(run, 0, 10)
    wait(run, 0, 10)
    assert run("cancel_waiting", waiting=1) == OK
    assert run("cancel_waiting", waiting=1) == refused("unknown_waiting")
    run("cancel", booking=1)
    assert booked(run) == []
    book(run, 0, 10)
    assert wait(run, 0, 10) == {"ok": True, "waiting": 2}


@pytest.mark.parametrize("number", [2, None, "1", [1]])
def test_unknown_waiting(run, number):
    assert run("cancel_waiting", waiting=number) == refused("unknown_waiting")


def test_booked_request_has_ended(run):
    book(run, 0, 10)
    wait(run, 0, 10)
    run("cancel", booking=1)
    assert run("cancel_waiting", waiting=1) == refused("unknown_waiting")


def test_waiting_of_unknown_room(run):
    assert run("waiting", room="red") == refused("unknown_room")
