import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def test_add_room(run):
    assert run("add_room", room="blue", seats=8) == OK
    assert run("add_room", room="blue", seats=8) == refused("exists")


def test_blanks_around_a_new_name_are_dropped(run):
    assert run("add_room", room="  blue \t", seats=8) == OK
    assert run("add_room", room="blue", seats=8) == refused("exists")
    assert run("bookings", room="blue") == {"ok": True, "bookings": []}


def test_only_making_a_room_drops_blanks(blue):
    assert blue("bookings", room=" blue ") == refused("unknown_room")


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_room_name(run, name):
    assert run("add_room", room=name, seats=8) == refused("bad_value")


def test_name_of_12_after_dropping_blanks(run):
    assert run("add_room", room=" " + "a" * 12 + " ", seats=8) == OK


@pytest.mark.parametrize("do", ["fly", None, ["book"]])
def test_unknown_command(run, do):
    assert run(do) == refused("unknown_command")
