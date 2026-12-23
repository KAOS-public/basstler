import pytest

from commands import answer
from state import State
from values import day_of, week_of

OK = {"ok": True}
DAY = 1440


def refused(code):
    return {"ok": False, "error": code}


@pytest.fixture
def run():
    state = State()

    def send(do, **fields):
        return answer(state, {"do": do, **fields})

    send("add_room", room="blue", seats=8)
    return send


def book(run, start, end, room="blue", **more):
    return run("book", room=room, start=start, end=end, person="ann", **more)


def booked(run, room="blue"):
    return [b["booking"] for b in run("bookings", room=room)["bookings"]]


def kinds(run):
    return [m["kind"] for m in run("messages", person="ann")["messages"]]


def test_time_may_stay_or_grow(run):
    assert run("now", time=0) == OK
    assert run("now", time=600) == OK
    assert run("now", time=600) == OK
    assert run("now", time=599) == refused("bad_value")


@pytest.mark.parametrize("time", [-1, 1.5, "600", None])
def test_bad_time(run, time):
    assert run("now", time=time) == refused("bad_value")


def test_booking_may_start_now_but_not_before(run):
    run("now", time=600)
    assert book(run, 599, 700) == refused("past")
    assert book(run, 599, 700, wait=True) == refused("past")
    assert book(run, 600, 700)["ok"]


def test_past_comes_after_unknown_room_and_before_too_small(run):
    run("now", time=600)
    assert book(run, 0, 10, room="red") == refused("unknown_room")
    assert book(run, 0, 10, people=9) == refused("past")
    assert run("block", room="red", start=0, end=10) == refused("unknown_room")


def test_series_and_block_cannot_start_in_the_past(run):
    run("now", time=600)
    series = run("book_series", room="blue", start=500, end=700,
                 person="ann", every=1, times=2)
    assert series == refused("past")
    assert run("block", room="blue", start=599, end=700) == refused("past")
    assert booked(run) == []
    assert run("block", room="blue", start=600, end=700)["ok"]


def test_move_to_the_past(run):
    book(run, 700, 800)
    run("now", time=600)
    move = run("move", booking=1, room="blue", start=599, end=650)
    assert move == refused("past")
    assert run("move", booking=1, room="blue", start=600, end=650)["ok"]


def test_started_booking_cannot_be_changed(run):
    book(run, 500, 700)
    book(run, 800, 900)
    run("now", time=501)
    assert run("cancel", booking=1) == refused("past")
    move = run("move", booking=1, room="blue", start=1000, end=1100, )
    assert move == refused("past")
    assert run("swap", first=1, second=2) == refused("past")
    assert run("swap", first=2, second=1) == refused("past")
    assert run("swap", first=1, second=9) == refused("unknown_booking")
    assert booked(run) == [1, 2]
    assert kinds(run) == ["booked", "booked"]


def test_booking_starting_now_can_be_cancelled(run):
    book(run, 500, 700)
    run("now", time=500)
    assert run("cancel", booking=1) == OK


def test_cancel_series_leaves_started_bookings(run):
    run("book_series", room="blue", start=100, end=200, person="ann",
        every=1, times=3)
    run("now", time=101)
    assert run("cancel_series", series=1) == {"ok": True, "cancelled": 2}
    assert booked(run) == [1]
    assert run("cancel_series", series=1) == refused("unknown_series")


def test_block_leaves_started_bookings(run):
    book(run, 500, 700)
    book(run, 700, 800)
    run("now", time=600)
    assert run("block", room="blue", start=600, end=900)["ok"]
    assert booked(run) == [1]
    assert kinds(run) == ["booked", "booked", "cancelled"]


def test_remove_room_is_silent_about_started_bookings(run):
    book(run, 500, 700)
    book(run, 700, 800)
    run("now", time=600)
    assert run("remove_room", room="blue") == OK
    sent = run("messages", person="ann")["messages"]
    assert [(m["kind"], m["booking"]) for m in sent[2:]] == [("cancelled", 2)]
    assert run("cancel", booking=1) == refused("unknown_booking")


def test_waiting_request_ends_once_its_start_has_passed(run):
    book(run, 500, 700)
    assert book(run, 600, 700, wait=True)["waiting"] == 1
    run("now", time=600)
    assert len(run("waiting", room="blue")["waiting"]) == 1
    run("now", time=601)
    assert run("waiting", room="blue")["waiting"] == []
    assert run("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert kinds(run) == ["booked"]


def test_free_and_find_begin_now(run):
    book(run, 700, 800)
    run("now", time=600)
    assert run("free", room="blue")["free"] == [
        {"start": 600, "end": 700}, {"start": 800, "end": DAY}]
    assert run("find", people=1, minutes=60)["start"] == 600


def test_free_and_find_on_a_past_day(run):
    run("now", time=DAY)
    assert run("free", room="blue", day=0)["free"] == []
    assert run("find", people=1, minutes=1, day=0) == refused("nothing_free")


def test_day_left_out_is_that_of_the_present_time(run):
    run("now", time=DAY + 30)
    assert run("free", room="blue")["free"] == [
        {"start": DAY + 30, "end": 2 * DAY}]
    assert run("find", people=1, minutes=1)["start"] == DAY + 30


def test_day_and_week_of_the_present_time():
    now = 8 * DAY + 5
    assert day_of({}, now) == 8
    assert week_of({}, now) == 1
    assert day_of({"day": 2}, now) == 2
    assert week_of({"week": 0}, now) == 0


def test_set_confirm_answers_with_the_value_before(run):
    assert run("set_confirm", minutes=1) == {"ok": True, "before": None}
    assert run("set_confirm", minutes=120) == {"ok": True, "before": 1}
    assert run("set_confirm", minutes=None) == {"ok": True, "before": 120}


@pytest.mark.parametrize("minutes", [0, -1, 1.5, "120"])
def test_bad_confirm_minutes(run, minutes):
    assert run("set_confirm", minutes=minutes) == refused("bad_value")
    assert run("set_confirm", minutes=None) == {"ok": True, "before": None}


def test_confirm(run):
    assert run("confirm", booking=1) == refused("unknown_booking")
    book(run, 500, 700)
    assert run("confirm", booking=1) == OK
    assert run("confirm", booking=1) == OK
    run("now", time=500)
    assert run("confirm", booking=1) == OK
    run("now", time=501)
    assert run("confirm", booking=1) == refused("past")
    assert kinds(run) == ["booked"]


def test_now_cancels_unconfirmed_bookings_that_are_due(run):
    for start in (599, 600, 719, 720):
        book(run, start, start + 1)
    run("set_confirm", minutes=120)
    assert booked(run) == [1, 2, 3, 4]
    run("now", time=600)
    assert booked(run) == [1, 4]
    assert kinds(run)[4:] == ["cancelled", "cancelled"]
    run("now", time=600)
    assert booked(run) == [1, 4]
    run("now", time=601)
    assert booked(run) == [1]


def test_now_keeps_confirmed_bookings(run):
    book(run, 700, 800)
    run("confirm", booking=1)
    run("set_confirm", minutes=120)
    run("now", time=700)
    assert booked(run) == [1]


def test_now_cancels_nothing_without_confirmation_needed(run):
    book(run, 700, 800)
    run("set_confirm", minutes=120)
    run("set_confirm", minutes=None)
    run("now", time=700)
    assert booked(run) == [1]


@pytest.mark.parametrize("room,start,end", [
    ("red", 700, 800), ("blue", 701, 800), ("blue", 700, 801)])
def test_moved_booking_must_be_confirmed_again(run, room, start, end):
    run("add_room", room="red", seats=8)
    book(run, 700, 800)
    run("confirm", booking=1)
    assert run("move", booking=1, room=room, start=start, end=end)["ok"]
    run("set_confirm", minutes=120)
    run("now", time=600)
    assert booked(run, room) == []


def test_move_to_the_same_place_and_time_keeps_confirmation(run):
    book(run, 700, 800)
    run("confirm", booking=1)
    run("move", booking=1, room="blue", start=700, end=800)
    run("set_confirm", minutes=120)
    run("now", time=600)
    assert booked(run) == [1]


def test_swapped_bookings_must_be_confirmed_again(run):
    book(run, 700, 800)
    book(run, 800, 900)
    run("confirm", booking=1)
    run("confirm", booking=2)
    assert run("swap", first=1, second=2)["ok"]
    run("set_confirm", minutes=500)
    run("now", time=600)
    assert booked(run) == []


def test_waiting_request_takes_the_place_of_an_unconfirmed_booking(run):
    book(run, 700, 800)
    book(run, 700, 800, wait=True)
    run("set_confirm", minutes=120)
    run("now", time=600)
    assert booked(run) == [2]
    assert kinds(run) == ["booked", "cancelled", "booked"]
    run("now", time=600)
    assert booked(run) == []
