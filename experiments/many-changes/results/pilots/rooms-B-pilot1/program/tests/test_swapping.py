import pytest

from helpers import OK, book, refused


@pytest.fixture(autouse=True)
def second_room(run):
    run("add_room", room="red", seats=4)


def swap(run, first=1, second=2):
    return run("swap", first=first, second=second)


def places(run):
    return {b["booking"]: (room, b["start"], b["end"], b["person"], b["people"])
            for room in ("blue", "red")
            for b in run("bookings", room=room)["bookings"]}


def state(run):
    return (places(run), run("messages", person="ann"),
            run("messages", person="bob"))


def assert_refused(run, error, first=1, second=2):
    before = state(run)
    assert swap(run, first, second) == refused(error)
    assert state(run) == before


def two_bookings(run):
    book(run, 0, 100)
    book(run, 200, 500, room="red", person="bob")


def test_rooms_and_times_are_exchanged(run):
    two_bookings(run)
    assert swap(run, 2, 1) == OK
    assert places(run) == {1: ("red", 200, 500, "ann", 1),
                           2: ("blue", 0, 100, "bob", 1)}
    assert run("messages", person="ann")["messages"][-1] == {
        "kind": "moved", "booking": 1, "room": "red", "start": 200,
        "end": 500}


def test_old_places_are_no_obstacle_in_one_room(run):
    book(run, 0, 100)
    book(run, 100, 300, person="bob")
    assert swap(run) == OK
    assert places(run) == {1: ("blue", 100, 300, "ann", 1),
                           2: ("blue", 0, 100, "bob", 1)}


def test_new_places_must_keep_the_gap_to_each_other(run):
    book(run, 0, 100)
    book(run, 100, 300)
    run("set_gap", room="blue", minutes=1)
    assert_refused(run, "taken")


@pytest.mark.parametrize("first, second, error", [
    (1, 1, "bad_value"), (9, 9, "bad_value"), (1, 1.0, "bad_value"),
    (1, 9, "unknown_booking"), (9, 1, "unknown_booking"),
    (1, "1", "unknown_booking"), (None, 2, "unknown_booking")])
def test_which_bookings(run, first, second, error):
    two_bookings(run)
    assert_refused(run, error, first, second)


@pytest.mark.parametrize("first, second", [(1, 2), (2, 1)])
def test_error_order_counts_across_both(run, first, second):
    run("book", room="blue", start=0, end=100, person="ann", people=5)
    book(run, 200, 300, room="red", person="bob")
    assert book(run, 110, 120)["ok"]
    run("set_gap", room="blue", minutes=50)
    # At blue 0 to 100, 2 would be too close; 1 has too many people for red.
    assert_refused(run, "too_small", first, second)


@pytest.mark.parametrize("command, fields, error", [
    ("set_hours", {"open": 0, "close": 400}, "outside_hours"),
    ("set_quota", {"person": "ann", "minutes": 200}, "over_quota"),
    ("set_quota", {"person": "bob", "minutes": 50}, "over_quota"),
])
def test_rules_for_new_bookings(run, command, fields, error):
    two_bookings(run)
    run(command, **fields)
    assert_refused(run, error)


def test_gap_to_a_third_booking(run):
    two_bookings(run)
    book(run, 100, 150, room="red")
    run("set_gap", room="red", minutes=60)
    assert_refused(run, "taken")


def test_blocked(run):
    book(run, 0, 100)
    book(run, 200, 500, room="red", person="bob")
    run("block", room="red", start=100, end=200)
    assert swap(run) == OK
    run("block", room="red", start=600, end=700)
    book(run, 600, 700)
    assert swap(run, 1, 3) == OK


def test_quota_counts_both_new_times_of_one_person(run):
    book(run, 0, 100)
    book(run, 200, 500, room="red")
    run("set_quota", person="ann", minutes=400)
    assert swap(run) == OK
    run("set_quota", person="ann", minutes=399)
    assert swap(run) == refused("over_quota")


def test_series_stays(run):
    run("book_series", room="blue", start=0, end=100, person="ann", every=1,
        times=1)
    book(run, 200, 500, room="red", person="bob")
    assert swap(run) == OK
    assert run("cancel_series", series=1) == {"ok": True, "cancelled": 1}


def test_waiting_is_tried_after_a_swap(run):
    two_bookings(run)
    book(run, 1000, 1050, person="cy")
    run("book", room="blue", start=1000, end=1050, person="bob", wait=True)
    run("set_quota", person="bob", minutes=340)
    run("cancel", booking=3)
    assert len(run("waiting", room="blue")["waiting"]) == 1
    assert swap(run) == OK
    assert run("waiting", room="blue")["waiting"] == []
