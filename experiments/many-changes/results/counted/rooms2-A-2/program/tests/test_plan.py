import pytest

DAY = 1440


def book(ask, start, room="blue", person="ann", **fields):
    return ask(
        "book", room=room, start=start, end=start + 60, person=person,
        **fields,
    )


def planned(ask, **fields):
    return [b["booking"] for b in ask("plan", **fields)["bookings"]]


def test_a_booking_shows_all_its_fields(blue):
    book(blue, 540, people=3)
    assert blue("plan", day=0) == {"ok": True, "bookings": [{
        "booking": 1, "room": "blue", "start": 540, "end": 600,
        "person": "ann", "people": 3, "confirmed": False,
    }]}


def test_empty_day(ask):
    assert ask("plan", day=0) == {"ok": True, "bookings": []}


def test_only_bookings_of_that_day(blue):
    for start in (DAY - 60, DAY, 2 * DAY - 60, 2 * DAY):
        book(blue, start)
    assert planned(blue, day=1) == [2, 3]
    assert planned(blue, day=1.0) == [2, 3]


def test_day_left_out_is_today(blue):
    book(blue, 0)
    book(blue, DAY)
    blue("now", time=DAY + 500)
    assert planned(blue) == [2]


def test_sorted_by_start_then_by_the_order_of_rooms(ask):
    for name, seats in [("red", 4), ("tiny", 2), ("big", 20), ("blue", 4)]:
        ask("add_room", room=name, seats=seats)
    book(ask, 600, room="big")
    for name in ("tiny", "red", "blue", "big"):
        book(ask, 60, room=name)
    book(ask, 0, room="tiny")
    assert planned(ask, day=0) == [6, 5, 4, 3, 2, 1]


def test_confirmed_until_the_booking_gets_a_place_again(blue):
    book(blue, 540)
    blue("confirm", booking=1)
    blue("rename_person", person="ann", name="bob")
    assert blue("plan", day=0)["bookings"][0]["confirmed"] is True
    blue("move", booking=1, room="blue", start=540, end=600)
    assert blue("plan", day=0)["bookings"][0]["confirmed"] is False


def test_first_cuts_the_list(blue):
    book(blue, 60)
    book(blue, 0)
    assert planned(blue, day=0, first=1) == [2]


@pytest.mark.parametrize("day", [-1, 0.5, "0", None, True])
def test_bad_day(ask, day):
    assert ask("plan", day=day) == {"ok": False, "error": "bad_value"}
