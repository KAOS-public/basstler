import pytest

from commands import answer
from store import Store

DAY = 1440
WEEK = 7 * DAY
OVER = {"ok": False, "error": "over_quota"}


@pytest.fixture
def store():
    store = Store()
    send(store, "add_room", room="blue", seats=8)
    send(store, "add_room", room="red", seats=8)
    return store


def send(store, do, **fields):
    return answer(store, {"do": do, **fields})


def set_quota(store, minutes, person="ann"):
    return send(store, "set_quota", person=person, minutes=minutes)


def book(store, start, end, person="ann", room="blue"):
    return send(store, "book", room=room, start=start, end=end, person=person)


def move(store, booking, start, end, room="blue"):
    return send(store, "move", booking=booking, room=room,
                start=start, end=end)


def test_set_quota_answers_the_quota_valid_until_then(store):
    assert set_quota(store, 300) == {"ok": True, "before": None}
    assert set_quota(store, 0) == {"ok": True, "before": 300}
    assert set_quota(store, None) == {"ok": True, "before": 0}
    assert set_quota(store, 5, person="bob") == {"ok": True, "before": None}


@pytest.mark.parametrize("minutes", [-1, 1.5, "60", [], {}])
def test_bad_quota_changes_nothing(store, minutes):
    assert set_quota(store, minutes) == {"ok": False, "error": "bad_value"}
    assert set_quota(store, None)["before"] is None


def test_quota_counts_all_rooms_and_may_be_reached_exactly(store):
    set_quota(store, 120)
    assert book(store, 0, 60)["ok"]
    assert book(store, DAY, DAY + 60, room="red")["ok"]
    assert book(store, 100, 101) == OVER
    assert book(store, 100, 160, person="bob")["ok"]


def test_quota_is_per_week(store):
    set_quota(store, 60)
    assert book(store, WEEK - 60, WEEK)["ok"]
    assert book(store, WEEK, WEEK + 60)["ok"]
    assert book(store, 2 * WEEK - 60, 2 * WEEK - 59) == OVER


def test_no_limit_again_and_cancelled_minutes_are_free(store):
    set_quota(store, 60)
    book(store, 0, 60)
    send(store, "cancel", booking=1)
    assert book(store, 0, 60)["ok"]
    set_quota(store, None)
    assert book(store, 100, 600)["ok"]


def test_existing_bookings_stay_but_cannot_move_while_over(store):
    book(store, 0, 120)
    set_quota(store, 60)
    assert len(send(store, "bookings", room="blue")["bookings"]) == 1
    assert move(store, 1, 200, 320) == OVER
    assert move(store, 1, 200, 260)["ok"]


def test_move_does_not_count_the_old_time(store):
    set_quota(store, 60)
    book(store, 0, 60)
    assert move(store, 1, 30, 90, room="red")["ok"]


def test_move_into_a_full_week_is_refused(store):
    set_quota(store, 60)
    book(store, 0, 60)
    book(store, WEEK, WEEK + 60)
    assert move(store, 2, 100, 160) == OVER
    assert send(store, "bookings", room="blue")["bookings"][1]["start"] == WEEK


def test_series_over_quota_books_nothing(store):
    set_quota(store, 100)
    refused = send(store, "book_series", room="blue", start=0, end=60,
                   person="ann", every=1, times=2)
    assert refused == OVER
    assert send(store, "bookings", room="blue")["bookings"] == []
    assert send(store, "messages", person="ann")["messages"] == []
    assert book(store, 0, 60)["booking"] == 1


def test_error_order(store):
    book(store, 0, 60, person="bob")
    set_quota(store, 0)
    assert book(store, 0, 60) == OVER
    send(store, "set_hours", open=100, close=200)
    assert book(store, 0, 60)["error"] == "outside_hours"


def test_free_ignores_quotas(store):
    set_quota(store, 0)
    assert send(store, "free", room="blue")["free"] == [
        {"start": 0, "end": DAY}]
