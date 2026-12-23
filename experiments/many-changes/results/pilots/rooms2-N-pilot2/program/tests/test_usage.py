import pytest

WEEK = 7 * 1440
BAD_VALUE = {"ok": False, "error": "bad_value"}


def book(run, room, start=100, end=220, **more):
    return run("book", room=room, start=start, end=end, person="ann", **more)


def used(run, **fields):
    return {r["room"]: r["minutes"] for r in run("usage", **fields)["rooms"]}


def nothing_but(**minutes):
    return {"hall": 0, "blue": 0, "red": 0, "green": 0, **minutes}


def test_every_room_in_list_order(run):
    assert run("usage", week=0) == {"ok": True, "rooms": [
        {"room": "hall", "minutes": 0}, {"room": "blue", "minutes": 0},
        {"room": "red", "minutes": 0}, {"room": "green", "minutes": 0}]}


def test_joined_room_counts_for_its_parts(run):
    book(run, "hall")
    assert used(run) == nothing_but(hall=120, blue=120, red=120)


def test_part_does_not_count_for_the_joined_room(run):
    book(run, "blue")
    assert used(run) == nothing_but(blue=120)


def test_joined_rooms_sharing_a_part_do_not_count_for_each_other(run):
    run("join", room="other", parts=["red", "green"])
    book(run, "other")
    assert used(run) == {**nothing_but(red=120, green=120), "other": 120}


def test_minutes_add_up(run):
    book(run, "hall")
    book(run, "blue", 300, 330)
    assert used(run) == nothing_but(hall=120, blue=150, red=120)


def test_only_bookings_of_that_week(run):
    book(run, "green", WEEK - 60, WEEK)
    book(run, "green", WEEK, WEEK + 30)
    assert used(run, week=0) == nothing_but(green=60)
    assert used(run, week=1) == nothing_but(green=30)
    assert used(run, week=2) == nothing_but()


def test_week_left_out_is_the_present_one(run):
    book(run, "green", WEEK, WEEK + 30)
    assert used(run) == nothing_but()
    run("now", time=WEEK + 500)
    assert used(run) == nothing_but(green=30)


def test_only_bookings_count(run):
    book(run, "blue")
    book(run, "blue", wait=True)
    run("block", room="green", start=0, end=500)
    assert used(run) == nothing_but(blue=120)
    run("cancel", booking=1)  # the waiting request takes its place
    assert used(run) == nothing_but(blue=120)
    run("cancel", booking=2)
    assert used(run) == nothing_but()


@pytest.mark.parametrize("week", [-1, 1.5, "0", None])
def test_bad_week(run, week):
    assert run("usage", week=week) == BAD_VALUE


def test_first_shortens_the_list(run):
    assert used(run, first=2) == {"hall": 0, "blue": 0}
    assert run("usage", first=0) == BAD_VALUE
