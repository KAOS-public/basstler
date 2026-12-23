import pytest

DAY = 1440


def book(run, room, start=100, end=200, **more):
    answer = run("book", room=room, start=start, end=end, person="ann", **more)
    assert answer["ok"]
    return answer["booking"]


def planned(run, **fields):
    return [entry["booking"] for entry in run("plan", **fields)["bookings"]]


def test_entry_has_all_fields(run):
    book(run, "green", people=2)
    assert run("plan", day=0) == {"ok": True, "bookings": [{
        "booking": 1, "room": "green", "start": 100, "end": 200,
        "person": "ann", "people": 2, "confirmed": False}]}


def test_confirmed_is_told_until_the_booking_moves(run):
    book(run, "green")
    run("confirm", booking=1)
    assert run("plan", day=0)["bookings"][0]["confirmed"] is True
    run("move", booking=1, room="green", start=300, end=400)
    assert run("plan", day=0)["bookings"][0]["confirmed"] is False


def test_sorted_by_start_before_room(run):
    late = book(run, "blue", 300, 400)
    early = book(run, "green", 100, 200)
    assert planned(run, day=0) == [early, late]


def test_same_start_in_the_order_of_room_lists(run):
    run("add_room", room="amber", seats=4)
    green = book(run, "green")
    red = book(run, "red")
    blue = book(run, "blue")
    amber = book(run, "amber")
    assert planned(run, day=0) == [blue, amber, red, green]


def test_joined_room_is_listed_once_in_its_place(run):
    green = book(run, "green")
    hall = book(run, "hall")
    assert planned(run, day=0) == [hall, green]
    assert run("plan", day=0)["bookings"][0]["room"] == "hall"


def test_only_bookings_of_that_day(run):
    first = book(run, "green", DAY - 60, DAY)
    second = book(run, "green", DAY, DAY + 60)
    assert planned(run, day=0) == [first]
    assert planned(run, day=1) == [second]
    assert planned(run, day=2) == []


def test_day_left_out_is_today_with_started_bookings(run):
    book(run, "green")
    today = book(run, "green", DAY + 100, DAY + 200)
    run("now", time=DAY + 150)
    assert planned(run) == [today]
    assert planned(run, day=0) == [1]


def test_first_shortens_the_list(run):
    book(run, "green", 300, 400)
    early = book(run, "red")
    assert planned(run, day=0, first=1) == [early]


@pytest.mark.parametrize("fields", [
    {"day": -1}, {"day": 1.5}, {"day": None}, {"first": 0},
])
def test_bad_values(run, fields):
    assert run("plan", **fields) == {"ok": False, "error": "bad_value"}
