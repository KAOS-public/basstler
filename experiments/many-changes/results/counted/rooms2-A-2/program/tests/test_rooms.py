import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def book(ask, start=540, end=600, room="blue", person="ann"):
    return ask("book", room=room, start=start, end=end, person=person)


def listed(ask, **fields):
    return ask("bookings", room="blue", **fields)["bookings"]


def test_add_room_once(ask):
    assert ask("add_room", room="blue", seats=8) == OK
    assert ask("add_room", room="blue", seats=8) == refused("exists")


def test_blanks_around_a_new_name_are_dropped(ask):
    assert ask("add_room", room="  blue ", seats=8) == OK
    assert ask("add_room", room="blue", seats=8) == refused("exists")
    assert book(ask)["ok"]


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_room_names(ask, name):
    assert ask("add_room", room=name, seats=8) == refused("bad_value")


def test_longest_name_is_measured_without_blanks(ask):
    assert ask("add_room", room=" " + "a" * 12 + " ", seats=8) == OK


def test_bookings_are_numbered_and_sorted_by_start(blue):
    assert book(blue, 600, 660) == {"ok": True, "booking": 1, "minutes": 60}
    assert book(blue, 540, 600, person="bob") == {
        "ok": True, "booking": 2, "minutes": 60,
    }
    assert blue("bookings", room="blue") == {"ok": True, "bookings": [
        {"booking": 2, "start": 540, "end": 600, "person": "bob", "people": 1},
        {"booking": 1, "start": 600, "end": 660, "person": "ann", "people": 1},
    ]}


@pytest.mark.parametrize("start, end", [
    (540, 600), (500, 541), (599, 700), (550, 560), (500, 700),
])
def test_overlap_is_taken(blue, start, end):
    book(blue)
    assert book(blue, start, end) == refused("taken")


def test_touching_and_other_rooms_are_free(blue):
    book(blue)
    assert book(blue, 480, 540)["ok"]
    assert book(blue, 600, 660)["ok"]
    blue("add_room", room="red", seats=8)
    assert book(blue, room="red")["ok"]


@pytest.mark.parametrize("start, end", [
    (-1, 10), (10, 10), (10, 9), (1.5, 10), (0, 10.5),
    ("0", 10), (0, None), (0, float("inf")),
])
def test_bad_times(blue, start, end):
    assert book(blue, start, end) == refused("bad_value")


def test_whole_float_is_a_whole_number(blue):
    assert book(blue, 540.0, 600.0)["ok"]
    assert listed(blue)[0]["start"] == 540


def test_cancel_frees_the_time_and_keeps_numbering(blue):
    book(blue)
    assert blue("cancel", booking=1) == OK
    assert blue("cancel", booking=1) == refused("unknown_booking")
    assert listed(blue) == []
    assert book(blue)["booking"] == 2


@pytest.mark.parametrize("number", [7, "1", [1], None])
def test_cancel_unknown_booking(blue, number):
    book(blue)
    assert blue("cancel", booking=number) == refused("unknown_booking")


def test_unknown_room(ask):
    assert book(ask) == refused("unknown_room")
    assert ask("bookings", room="blue") == refused("unknown_room")


def test_bad_value_comes_before_unknown_room(ask):
    assert book(ask, 10, 5) == refused("bad_value")
    assert ask("bookings", room="blue", first=0) == refused("bad_value")


@pytest.mark.parametrize("do", ["fly", None, ["book"]])
def test_unknown_command(ask, do):
    assert ask(do, first=0) == refused("unknown_command")


def test_first_limits_the_list(blue):
    for start in (20, 0, 10):
        book(blue, start, start + 10)
    assert [b["start"] for b in listed(blue, first=2)] == [0, 10]
    assert len(listed(blue, first=9)) == 3


@pytest.mark.parametrize("first", [0, -1, 1.5, "1", None])
def test_bad_first(blue, first):
    assert blue("bookings", room="blue", first=first) == refused("bad_value")


def test_first_is_ignored_by_commands_that_change(ask):
    assert ask("add_room", room="blue", seats=8, first=0) == OK
