import pytest


def test_book_list_and_cancel(blue):
    assert blue.book() == {"ok": True, "booking": 1, "minutes": 60}
    assert blue.book(600, 660) == {"ok": True, "booking": 2, "minutes": 120}
    assert blue("bookings", room="blue", first=1)["bookings"] == [
        {"booking": 1, "start": 540, "end": 600, "person": "ann", "people": 1}
    ]
    assert blue("cancel", booking=1) == {"ok": True}
    assert blue.error("cancel", booking=1) == "unknown_booking"


@pytest.mark.parametrize(
    "start, end, people", [(-1, 5, 1), (5, 5, 1), (1.0, 5, 1), (1, 5, 0)]
)
def test_bad_values_come_before_unknown_room(client, start, end, people):
    assert client.book(start, end, people=people)["error"] == "bad_value"


@pytest.mark.parametrize("do", ["nope", None, ["book"]])
def test_unknown_command(client, do):
    assert client.error(do) == "unknown_command"


def test_error_order(blue):
    blue("set_hours", open=480, close=1080)
    blue("block", room="blue", start=600, end=660)
    blue("set_quota", person="ann", minutes=0)
    assert blue.book(0, 60, people=9)["error"] == "too_small"
    assert blue.book(0, 60)["error"] == "outside_hours"
    assert blue.book(600, 660)["error"] == "blocked"
    assert blue.book()["error"] == "over_quota"
    blue("now", time=100)
    assert blue.book(0, 60, people=9)["error"] == "past"


def test_hours_apply_within_one_day(blue):
    assert blue.book(1380, 1440)["ok"]
    assert blue.book(2870, 2890)["error"] == "outside_hours"
    before = {"open": 0, "close": 1440}
    assert blue("set_hours", open=480, close=1080) == {"ok": True, "before": before}
    assert blue.error("set_hours", open=5, close=1441) == "bad_value"
    assert blue.numbers() == [1]


def test_move_ignores_own_time_and_keeps_data(blue):
    blue.book(people=3)
    assert blue("move", booking=1, room="blue", start=570, end=660) == {
        "ok": True,
        "minutes": 90,
    }
    assert blue("bookings", room="blue")["bookings"][0]["people"] == 3
    assert blue.kinds() == ["booked", "moved"]


def test_refused_move_changes_nothing(blue):
    blue.book()
    blue.book(700, 760)
    assert blue.error("move", booking=1, room="blue", start=710, end=720) == "taken"
    assert blue("bookings", room="blue")["bookings"][0]["start"] == 540
    assert blue.kinds() == ["booked", "booked"]


def test_swap(blue):
    blue.room("red", 2)
    blue.book()
    blue.book(700, 730, room="red", person="bob")
    assert blue("swap", first=1, second=2) == {"ok": True, "minutes": 90}
    assert blue.numbers("red") == [1]
    assert blue.numbers() == [2]
    assert blue.error("swap", first=9, second=9) == "bad_value"
    assert blue.error("swap", first=1, second=9) == "unknown_booking"


def test_swap_answers_the_earliest_error_of_both(blue):
    blue.room("red", 2)
    blue.book(people=5)
    blue.book(700, 730, room="red", person="bob")
    blue("set_quota", person="bob", minutes=0)
    assert blue.error("swap", first=1, second=2) == "too_small"
    assert blue.numbers() == [1]


def test_swap_keeps_the_gap_between_the_two_new_places(blue):
    blue.book()
    blue.book(600, 660)
    blue("set_gap", room="blue", minutes=5)
    assert blue.error("swap", first=1, second=2) == "taken"


def test_gap(blue):
    assert blue("set_gap", room="blue", minutes=15) == {"ok": True, "before": 0}
    blue.book()
    assert blue.book(614, 700)["error"] == "taken"
    assert blue.book(465, 526)["error"] == "taken"
    assert blue.book(615, 700)["ok"]
