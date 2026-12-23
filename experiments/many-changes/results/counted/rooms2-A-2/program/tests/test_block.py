import pytest

DAY = 1440
OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def book(ask, start=600, end=660, person="ann", **fields):
    return ask(
        "book", room="blue", start=start, end=end, person=person, **fields
    )


def block(ask, start=600, end=720, room="blue"):
    return ask("block", room=room, start=start, end=end)


def numbers(ask, room="blue"):
    listed = ask("bookings", room=room)["bookings"]
    return [b["booking"] for b in listed]


def free(ask, day=0):
    found = ask("free", room="blue", day=day)["free"]
    return [(s["start"], s["end"]) for s in found]


def test_blocks_are_numbered_and_listed_by_room(blue):
    blue("add_room", room="red", seats=2)
    assert block(blue) == {"ok": True, "block": 1}
    assert block(blue, room="red") == {"ok": True, "block": 2}
    assert block(blue, 0, 3 * DAY) == {"ok": True, "block": 3}
    listed = [
        {"block": 1, "start": 600, "end": 720},
        {"block": 3, "start": 0, "end": 3 * DAY},
    ]
    assert blue("blocks", room="blue") == {"ok": True, "blocks": listed}
    assert blue("blocks", room="blue", first=1)["blocks"] == listed[:1]


@pytest.mark.parametrize("fields", [
    {"start": -1, "end": 10}, {"start": 10, "end": 10},
    {"start": 1.5, "end": 10}, {"start": 0, "end": "10"},
])
def test_bad_times(ask, fields):
    assert ask("block", room="none", **fields) == refused("bad_value")


def test_unknown_room(ask):
    assert block(ask) == refused("unknown_room")
    assert ask("blocks", room="blue") == refused("unknown_room")


def test_overlapping_bookings_of_the_room_are_cancelled(blue):
    blue("add_room", room="red", seats=2)
    for start, end in [(540, 600), (600, 610), (630, 660), (710, 730),
                       (730, 780)]:
        book(blue, start, end, person=str(start))
    blue("book", room="red", start=600, end=660, person="bob")
    blue("set_gap", room="blue", minutes=60)
    block(blue)
    assert numbers(blue) == [1, 5]
    assert numbers(blue, "red") == [6]
    sent = blue("messages", person="600")["messages"]
    assert [m["kind"] for m in sent] == ["booked", "cancelled"]


def test_block_over_several_days_cancels_on_each(blue):
    blue("book_series", room="blue", start=600, end=660, person="ann",
         every=1, times=4)
    block(blue, DAY, 2 * DAY + 601)
    assert numbers(blue) == [1, 4]
    assert free(blue, 1) == []


@pytest.mark.parametrize("start, end", [
    (590, 601), (600, 720), (719, 730), (540, 780),
])
def test_no_booking_may_overlap_a_block(blue, start, end):
    block(blue)
    assert book(blue, start, end) == refused("blocked")
    assert book(blue, start, end, wait=True) == refused("blocked")


def test_bookings_keep_the_gap_from_a_block(blue):
    blue("set_gap", room="blue", minutes=30)
    block(blue)
    assert free(blue) == [(0, 570), (750, DAY)]
    assert book(blue, 540, 600) == refused("blocked")
    assert book(blue, 720, 780) == refused("blocked")


def test_move_and_series_are_refused(blue):
    book(blue, 0, 60)
    block(blue, DAY, DAY + 200)
    moved = blue("move", booking=1, room="blue", start=DAY, end=DAY + 30)
    assert moved == refused("blocked")
    series = blue("book_series", room="blue", start=100, end=130,
                  person="bob", every=1, times=2)
    assert series == refused("blocked")
    assert numbers(blue) == [1]


def test_order_of_errors(blue):
    block(blue)
    blue("set_quota", person="ann", minutes=0)
    assert book(blue, people=9) == refused("too_small")
    assert book(blue) == refused("blocked")
    blue("set_hours", open=0, close=60)
    assert book(blue) == refused("outside_hours")


def test_unblock(blue):
    block(blue)
    assert blue("unblock", block=1) == OK
    assert blue("blocks", room="blue")["blocks"] == []
    assert blue("unblock", block=1) == refused("unknown_block")
    assert book(blue)["ok"]
    assert block(blue)["block"] == 2


@pytest.mark.parametrize("number", [0, 2, "1", True, None, [1], 1.5])
def test_unknown_block(blue, number):
    block(blue)
    assert blue("unblock", block=number) == refused("unknown_block")


def test_waiting_is_booked_once_the_block_ends(blue):
    book(blue)
    book(blue, person="bob", wait=True)
    block(blue)
    assert numbers(blue) == []
    assert len(blue("waiting", room="blue")["waiting"]) == 1
    blue("unblock", block=1)
    assert numbers(blue) == [2]


def test_time_freed_by_a_block_goes_to_what_waits(blue):
    book(blue, 540, 660)
    book(blue, 540, 600, person="bob", wait=True)
    block(blue)
    assert numbers(blue) == [2]
