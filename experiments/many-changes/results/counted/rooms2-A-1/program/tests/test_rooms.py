import pytest

OK = {"ok": True}


def refused(code):
    return {"ok": False, "error": code}


def test_add_room(send):
    assert send("add_room", room="blue", seats=8) == OK
    assert send("add_room", room="blue", seats=8) == refused("exists")


def test_blanks_around_new_name_are_dropped(send):
    assert send("add_room", room="  blue ", seats=8) == OK
    assert send("add_room", room="blue", seats=8) == refused("exists")
    assert send("bookings", room="blue") == {"ok": True, "bookings": []}


def test_blanks_are_kept_when_no_room_is_made(send):
    send("add_room", room="blue", seats=8)
    assert send("bookings", room=" blue") == refused("unknown_room")


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_room_name(send, name):
    assert send("add_room", room=name, seats=8) == refused("bad_value")


def test_longest_room_name_counts_without_blanks(send):
    assert send("add_room", room=" " + "a" * 12 + " ", seats=8) == OK
