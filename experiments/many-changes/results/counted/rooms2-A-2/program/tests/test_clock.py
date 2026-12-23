import pytest

import commands

OK = {"ok": True}
DAY = 1440


def refused(code):
    return {"ok": False, "error": code}


def book(ask, start, end=None, person="ann", room="blue", **fields):
    return ask(
        "book", room=room, start=start, end=end or start + 60,
        person=person, **fields
    )


def numbers(ask, room="blue"):
    return [b["booking"] for b in ask("bookings", room=room)["bookings"]]


def kinds(ask, person="ann"):
    sent = ask("messages", person=person)["messages"]
    return [(m["kind"], m["booking"]) for m in sent]


def test_time_never_goes_back(ask):
    assert ask("now", time=0) == OK
    assert ask("now", time=600.0) == OK
    assert ask("now", time=600) == OK
    assert ask("now", time=599) == refused("bad_value")


@pytest.mark.parametrize("value", [-1, 1.5, "600", None, True])
def test_bad_time(ask, value):
    assert ask("now", time=value) == refused("bad_value")


def test_time_left_out(ask):
    assert ask("now") == refused("bad_value")


def test_nothing_is_put_before_now(blue):
    book(blue, 700)
    blue("now", time=600)
    assert book(blue, 599) == refused("past")
    assert book(blue, 599, wait=True) == refused("past")
    assert blue("block", room="blue", start=599, end=900) == refused("past")
    assert blue(
        "move", booking=1, room="blue", start=599, end=659
    ) == refused("past")
    assert blue(
        "book_series", room="blue", start=599, end=659, person="ann",
        every=1, times=2,
    ) == refused("past")
    assert book(blue, 600, 660)["booking"] == 2
    assert blue("block", room="blue", start=800, end=900)["block"] == 1


def test_order_of_errors(blue):
    blue("now", time=600)
    assert book(blue, 0, room="none") == refused("unknown_room")
    assert book(blue, 0, people=9) == refused("past")
    assert blue(
        "move", booking=1, room="blue", start=0, end=1
    ) == refused("unknown_booking")
    assert blue("block", room="none", start=0, end=1) == refused(
        "unknown_room"
    )


def test_started_bookings_stay(blue):
    book(blue, 500)
    book(blue, 700)
    blue("now", time=501)
    assert blue("cancel", booking=1) == refused("past")
    assert blue(
        "move", booking=1, room="blue", start=900, end=960
    ) == refused("past")
    assert blue("swap", first=1, second=2) == refused("past")
    assert blue("swap", first=2, second=1) == refused("past")
    assert numbers(blue) == [1, 2]


def test_a_booking_starting_now_can_be_cancelled(blue):
    book(blue, 600)
    blue("now", time=600)
    assert blue("cancel", booking=1) == OK


def test_block_leaves_started_bookings(blue):
    book(blue, 500, 700)
    book(blue, 700)
    blue("now", time=600)
    assert blue("block", room="blue", start=600, end=800)["ok"]
    assert numbers(blue) == [1]
    assert kinds(blue)[2:] == [("cancelled", 2)]


def test_cancel_series_counts_only_what_has_not_started(blue):
    blue(
        "book_series", room="blue", start=540, end=600, person="ann",
        every=1, times=3,
    )
    blue("now", time=541)
    assert blue("cancel_series", series=1) == {"ok": True, "cancelled": 2}
    assert numbers(blue) == [1]
    assert blue("cancel_series", series=1) == refused("unknown_series")


def test_remove_room_is_silent_about_started_bookings(blue):
    book(blue, 500)
    book(blue, 700)
    blue("now", time=600)
    assert blue("remove_room", room="blue") == OK
    assert kinds(blue)[2:] == [("cancelled", 2)]


def test_waiting_requests_end_without_a_message(blue):
    book(blue, 500, 700)
    book(blue, 500, person="bob", wait=True)
    book(blue, 600, person="cat", wait=True)
    blue("now", time=600)
    assert [w["waiting"] for w in blue("waiting", room="blue")["waiting"]] == [
        2
    ]
    assert kinds(blue, "bob") == []


def test_free_and_find_begin_at_now_and_today(blue):
    blue("now", time=DAY + 600)
    today = {"start": DAY + 600, "end": 2 * DAY}
    assert blue("free", room="blue")["free"] == [today]
    assert blue("free", room="blue", day=0)["free"] == []
    assert blue("find", people=1, minutes=10)["start"] == DAY + 600
    assert blue("find", people=1, minutes=10, day=0) == refused(
        "nothing_free"
    )


def test_ended_blocks_are_gone(blue):
    blue("block", room="blue", start=0, end=600)
    blue("block", room="blue", start=0, end=601)
    blue("now", time=600)
    assert [b["block"] for b in blue("blocks", room="blue")["blocks"]] == [2]
    assert blue("unblock", block=1) == refused("unknown_block")


def test_a_command_added_later_cannot_book_the_past(blue, monkeypatch):
    def later(store, command):
        store.book("blue", 0, 10, "ann", 1)
        return {}

    monkeypatch.setitem(commands.COMMANDS, "later", commands.Command(later))
    blue("now", time=1)
    assert blue("later") == refused("past")
