"""Blocking a room for some time."""
import pytest

from conftest import move, refused

OK = {"ok": True}
DAY = 1440


def book(send, start, end, person="ann", **fields):
    fields = {"room": "blue", **fields}
    return send("book", start=start, end=end, person=person, **fields)


def block(send, start=600, end=720, room="blue"):
    return send("block", room=room, start=start, end=end)


def blocks(send, **fields):
    return send("blocks", **{"room": "blue", **fields})["blocks"]


def numbers(send):
    return [b["booking"] for b in send("bookings", room="blue")["bookings"]]


def test_block_and_list_highest_first(blue):
    assert block(blue, 600.0, 720.0) == {"ok": True, "block": 1}
    blue("add_room", room="red", seats=2)
    assert block(blue, room="red")["block"] == 2
    assert block(blue, 0, 3 * DAY)["block"] == 3
    found = blocks(blue)
    assert found == [{"block": 3, "start": 0, "end": 3 * DAY},
                     {"block": 1, "start": 600, "end": 720}]
    assert repr(found[1]["start"]) == "600"
    assert blocks(blue, first=1) == found[:1]


def test_unblock(blue):
    block(blue)
    assert blue("unblock", block=1.0) == OK
    assert blocks(blue) == []
    assert blue("unblock", block=1) == refused("unknown_block")
    assert book(blue, 600, 720)["ok"]
    assert block(blue)["block"] == 2


@pytest.mark.parametrize("number", [2, 0, "1", None, 1.5, [1]])
def test_unknown_block(blue, number):
    block(blue)
    assert blue("unblock", block=number) == refused("unknown_block")


@pytest.mark.parametrize("fields, error", [
    ({"start": -1}, "bad_value"),
    ({"end": 600}, "bad_value"),
    ({"room": "no", "end": 600}, "bad_value"),
    ({"room": "no"}, "unknown_room"),
])
def test_refused_block(blue, fields, error):
    assert block(blue, **fields) == refused(error)
    assert block(blue)["block"] == 1


def test_blocks_errors(blue):
    assert blue("blocks", room="no") == refused("unknown_room")
    assert blue("blocks", room="no", first=0) == refused("bad_value")


def test_overlapping_bookings_are_cancelled_in_their_room_only(blue):
    blue("set_gap", room="blue", minutes=0)
    book(blue, 700, 760, "bo")
    book(blue, 540, 600)
    book(blue, 600, 630)
    book(blue, 760, 770, "cy")
    blue("add_room", room="red", seats=2)
    book(blue, 600, 720, room="red")
    blue("set_gap", room="blue", minutes=60)
    block(blue)
    assert numbers(blue) == [2, 4]
    assert blue("cancel", booking=1) == refused("unknown_booking")
    sent = blue("messages", person="ann")["messages"]
    assert [(m["kind"], m["booking"]) for m in sent[-1:]] == [("cancelled", 3)]


@pytest.mark.parametrize("start, end", [
    (599, 601), (600, 720), (719, 800), (0, DAY), (650, 660),
])
def test_blocked(blue, start, end):
    block(blue)
    assert book(blue, start, end) == refused("blocked")
    assert book(blue, start, end, wait=True) == refused("blocked")


def test_touching_is_allowed_without_a_gap(blue):
    block(blue)
    assert book(blue, 540, 600)["ok"]
    assert book(blue, 720, 780)["ok"]
    assert numbers(blue) == [1, 2]


def test_order_of_errors(blue):
    block(blue)
    blue("set_quota", person="ann", minutes=0)
    assert book(blue, 600, 700) == refused("blocked")
    assert book(blue, 600, 700, people=9) == refused("too_small")
    blue("set_hours", open=0, close=650)
    assert book(blue, 600, 700) == refused("outside_hours")


def test_move_and_series(blue):
    book(blue, 0, 60)
    block(blue, DAY + 600, DAY + 720)
    assert move(blue, DAY + 600, DAY + 660) == refused("blocked")
    assert blue("book_series", room="blue", start=600, end=660, person="ann",
                every=1, times=2) == refused("blocked")
    assert numbers(blue) == [1]


def test_free_leaves_out_blocks_with_the_gap(blue):
    blue("set_gap", room="blue", minutes=30)
    block(blue)
    assert blue("free", room="blue")["free"] == [
        {"start": 0, "end": 570}, {"start": 750, "end": DAY}]
    block(blue, 0, 2 * DAY)
    assert blue("free", room="blue", day=1)["free"] == []


def test_waiting_is_booked_after_unblock_or_a_cancelling_block(blue):
    book(blue, 540, 660, "bo")
    book(blue, 540, 600, wait=True)
    block(blue)  # cancels bo's booking, which frees the time before
    assert numbers(blue) == [2]
    blue("unblock", block=1)
    book(blue, 600, 700, "bo")
    book(blue, 650, 700, wait=True)
    block(blue)
    assert len(blue("waiting", room="blue")["waiting"]) == 1
    blue("unblock", block=2)
    assert blue("waiting", room="blue")["waiting"] == []


def test_a_series_with_all_bookings_blocked_is_gone(blue):
    blue("book_series", room="blue", start=600, end=660, person="ann",
         every=1, times=2)
    block(blue, 0, 2 * DAY)
    assert blue("cancel_series", series=1) == refused("unknown_series")
    sent = blue("messages", person="ann")["messages"]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("booked", 1), ("booked", 2), ("cancelled", 1), ("cancelled", 2)]
