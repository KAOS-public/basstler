import pytest


def test_book_list_cancel(blue):
    assert blue.book(600, 660, people=2) == {"ok": True, "booking": 1}
    assert blue.book(540, 600) == {"ok": True, "booking": 2}
    listed = blue.ok("bookings", room="blue")["bookings"]
    assert [b["booking"] for b in listed] == [2, 1]
    assert listed[0] == {"booking": 2, "start": 540, "end": 600,
                         "person": "ann", "people": 1}
    assert blue.ok("cancel", booking=1) == {}
    assert blue.error("cancel", booking=1) == "unknown_booking"


@pytest.mark.parametrize("fields, error", [
    ({"start": -1}, "bad_value"),
    ({"end": 540}, "bad_value"),
    ({"start": 1.5}, "bad_value"),
    ({"people": 0, "room": "none"}, "bad_value"),
    ({"room": "none"}, "unknown_room"),
    ({"people": 9, "start": 1400, "end": 1500}, "too_small"),
    ({"start": 1400, "end": 1500}, "outside_hours"),
])
def test_refused_book(blue, fields, error):
    assert blue.book(**fields)["error"] == error


def test_commands_and_rooms(blue):
    assert blue.error("dance") == "unknown_command"
    assert blue.error("add_room", room="blue", seats=0) == "bad_value"
    assert blue.error("add_room", room="blue", seats=2) == "exists"
    blue.ok("add_room", room="red", seats=2)
    blue.ok("add_room", room="amber", seats=8)
    assert [r["room"] for r in blue.ok("rooms")["rooms"]] == ["red", "amber", "blue"]


def test_day_and_hours(blue):
    assert blue.book(1380, 1440)["ok"]
    blue.ok("set_hours", open=480, close=1080)
    assert blue.book(470, 500)["error"] == "outside_hours"
    assert blue.book(1020, 1080)["ok"]
    assert blue.error("set_hours", open=0, close=1441) == "bad_value"
    assert blue.error("move", booking=1, room="blue",
                      start=1380, end=1440) == "outside_hours"


def test_move(blue):
    blue.book(540, 600)
    blue.book(600, 660)
    assert blue.error("move", booking=1, room="blue", start=570, end=630) == "taken"
    blue.ok("move", booking=1, room="blue", start=510, end=570)
    assert blue.error("move", booking=9, room="no", start=0, end=1) == "unknown_room"


def test_gap(blue):
    blue.book(540, 600)
    blue.ok("set_gap", room="blue", minutes=15)
    assert blue.book(610, 660)["error"] == "taken"
    assert blue.book(480, 530)["error"] == "taken"
    assert blue.book(615, 660)["ok"]


def test_swap(blue):
    blue.ok("add_room", room="red", seats=2)
    blue.book(540, 600, people=2)
    blue.book(600, 720, room="red", person="bob")
    blue.ok("swap", first=1, second=2)
    assert blue.ok("bookings", room="red")["bookings"][0]["booking"] == 1
    assert blue.error("swap", first=7, second=7) == "bad_value"


def test_swap_keeps_new_gap_between_the_two(blue):
    blue.book(540, 600)
    blue.book(600, 660)
    blue.ok("set_gap", room="blue", minutes=5)
    assert blue.error("swap", first=1, second=2) == "taken"


def test_quota(blue):
    blue.ok("set_quota", person="ann", minutes=100)
    assert blue.book(540, 600)["ok"]
    assert blue.book(540, 600)["error"] == "over_quota"
    assert blue.book(7 * 1440, 7 * 1440 + 60)["ok"]
    blue.ok("move", booking=1, room="blue", start=600, end=700)
    assert blue.error("move", booking=1, room="blue",
                      start=600, end=701) == "over_quota"
    blue.ok("set_quota", person="ann", minutes=None)
    assert blue.book(0, 300)["ok"]


def test_series(blue):
    blue.book(2 * 1440, 2 * 1440 + 60)
    refused = dict(room="blue", start=0, end=60, person="bob", every=1, times=3)
    assert blue.error("book_series", **refused) == "taken"
    assert blue.ok("messages", person="bob") == {"messages": []}
    answer = blue.ok("book_series", **{**refused, "times": 2})
    assert answer == {"series": 1, "bookings": [2, 3]}
    assert blue.ok("cancel_series", series=1) == {"cancelled": 2}
    assert blue.error("cancel_series", series=1) == "unknown_series"
    assert blue.error("cancel_series", series=None) == "unknown_series"


def test_series_counts_its_own_bookings_towards_quota(blue):
    blue.ok("set_quota", person="ann", minutes=90)
    assert blue.error("book_series", room="blue", start=0, end=60, person="ann",
                      every=1, times=2) == "over_quota"
