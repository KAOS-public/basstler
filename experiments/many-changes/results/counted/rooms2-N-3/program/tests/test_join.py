import pytest

from helpers import OK, move, refused


@pytest.fixture
def hall(send):
    """blue, red and green; hall joins blue and red, wing red and green."""
    for room, seats in [("blue", 8), ("red", 4), ("green", 2)]:
        send("add_room", room=room, seats=seats)
    join(send, "hall", ["blue", "red"])
    join(send, "wing", ["red", "green"])
    return send


def join(send, room, parts):
    return send("join", room=room, parts=parts)


def book(send, room, start=600, end=660, person="ann", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def block(send, room, start=600, end=660):
    return send("block", room=room, start=start, end=end)


def listed(send, do, room):
    return send(do, room=room)[do]


def seats_of(send):
    return {r["room"]: r["seats"] for r in send("rooms")["rooms"]}


def test_joined_room_has_the_seats_of_its_parts(hall):
    assert seats_of(hall)["hall"] == 12
    assert book(hall, "hall", people=13) == refused("too_small")
    assert book(hall, "hall", people=12)["ok"]
    assert hall("set_gap", room="wing", minutes=0)["before"] == 0


def test_name_is_stripped_and_repeated_parts_count_once(hall):
    assert join(hall, " big ", ["blue", "green", "blue"]) == OK
    assert seats_of(hall)["big"] == 10


@pytest.mark.parametrize("room, parts, error", [
    ("  ", ["blue", "red"], "bad_value"),
    ("x" * 13, ["blue", "red"], "bad_value"),
    ("new", [], "bad_value"),
    ("new", ["blue"], "bad_value"),
    ("new", ["blue", "blue"], "bad_value"),
    ("new", ["gone"], "bad_value"),
    ("new", "blue", "bad_value"),
    ("new", ["hall", "green"], "bad_value"),
    ("new", ["gone", "hall"], "bad_value"),
    ("blue", ["gone", "red"], "unknown_room"),
    ("blue", ["red", "green"], "exists"),
])
def test_refused_join(hall, room, parts, error):
    before = seats_of(hall)
    assert join(hall, room, parts) == refused(error)
    assert seats_of(hall) == before


@pytest.mark.parametrize("first, second", [
    ("hall", "blue"), ("blue", "hall"), ("hall", "wing"), ("wing", "hall"),
])
def test_rooms_in_the_way_are_taken_and_blocked(hall, first, second):
    book(hall, first)
    assert book(hall, second) == refused("taken")
    assert block(hall, first, 700, 800)["ok"]
    assert book(hall, second, 700, 800) == refused("blocked")


@pytest.mark.parametrize("first, second", [
    ("blue", "red"), ("blue", "wing"), ("hall", "green"),
])
def test_rooms_not_in_the_way_are_independent(hall, first, second):
    book(hall, first)
    block(hall, first, 700, 800)
    assert book(hall, second)["ok"]
    assert book(hall, second, 700, 800)["ok"]


def test_lists_show_only_the_room_itself(hall):
    book(hall, "hall")
    book(hall, "blue", person="bob", wait=True)
    block(hall, "hall", 700, 800)
    for do in ["bookings", "blocks"]:
        assert len(listed(hall, do, "hall")) == 1
        assert listed(hall, do, "blue") == []
    assert len(listed(hall, "waiting", "blue")) == 1
    assert listed(hall, "waiting", "hall") == []


def test_free_and_find_see_rooms_in_the_way(hall):
    book(hall, "blue", 0, 60)
    block(hall, "green", 100, 1440)
    assert listed(hall, "free", "hall") == [{"start": 60, "end": 1440}]
    assert listed(hall, "free", "wing") == [{"start": 0, "end": 100}]
    found = hall("find", people=12, minutes=60)
    assert found == {**OK, "room": "hall", "start": 60}


@pytest.mark.parametrize("gapped", ["blue", "hall"])
@pytest.mark.parametrize("first, second", [("blue", "hall"), ("hall", "blue")])
def test_larger_gap_of_the_two_rooms(hall, gapped, first, second):
    hall("set_gap", room=gapped, minutes=30)
    book(hall, first)
    for start, end in [(540, 571), (689, 720)]:
        assert book(hall, second, start, end) == refused("taken")
    assert listed(hall, "free", second) == [
        {"start": 0, "end": 570}, {"start": 690, "end": 1440}
    ]
    assert book(hall, second, 690, 720)["ok"]


@pytest.mark.parametrize("gapped", ["blue", "hall"])
@pytest.mark.parametrize("first, second", [("blue", "hall"), ("hall", "blue")])
def test_larger_gap_of_the_two_rooms_towards_blocks(hall, gapped, first,
                                                    second):
    hall("set_gap", room=gapped, minutes=30)
    block(hall, first, 600, 660)
    for start, end in [(540, 571), (689, 720)]:
        assert book(hall, second, start, end) == refused("blocked")
    assert listed(hall, "free", second) == [
        {"start": 0, "end": 570}, {"start": 690, "end": 1440}
    ]
    assert book(hall, second, 690, 720)["ok"]


def test_gap_of_the_common_part_does_not_count(hall):
    hall("set_gap", room="red", minutes=30)
    book(hall, "hall")
    assert book(hall, "wing", 660, 700)["ok"]


def test_block_cancels_bookings_of_rooms_in_the_way(hall):
    book(hall, "wing", 700, 760)
    book(hall, "blue", 600, 660)
    book(hall, "green", 760, 790)
    block(hall, "hall", 600, 800)
    assert listed(hall, "bookings", "wing") == []
    assert listed(hall, "bookings", "blue") == []
    assert len(listed(hall, "bookings", "green")) == 1
    sent = hall("messages", person="ann")["messages"][3:]
    assert [(m["kind"], m["room"]) for m in sent] == [
        ("cancelled", "wing"), ("cancelled", "blue")
    ]


def test_move_swap_and_series_respect_rooms_in_the_way(hall):
    book(hall, "hall")
    book(hall, "green", 700, 760)
    book(hall, "blue", 800, 860)
    assert move(hall, 600, 660, booking=3) == refused("taken")
    series = hall("book_series", room="red", start=600, end=660,
                  person="ann", every=1, times=2)
    assert series == refused("taken")
    assert move(hall, 610, 670, booking=1, room="wing")["ok"]
    assert hall("swap", first=2, second=3)["ok"]


def test_swap_checks_both_new_places_against_each_other(hall):
    book(hall, "blue", 600, 660)
    book(hall, "green", 600, 660)
    book(hall, "hall", 700, 760)
    hall("set_gap", room="hall", minutes=60)
    assert hall("swap", first=2, second=3) == refused("taken")


def test_waiting_request_gets_booked_when_the_way_is_clear(hall):
    book(hall, "hall")
    book(hall, "blue", person="bob", wait=True)
    hall("cancel", booking=1)
    assert len(listed(hall, "bookings", "blue")) == 1


def test_removing_a_part_removes_its_joined_rooms(hall):
    book(hall, "hall")
    book(hall, "wing", 700, 760)
    book(hall, "hall", person="bob", wait=True)
    block(hall, "wing", 800, 860)
    assert hall("remove_room", room="red") == OK
    assert seats_of(hall) == {"blue": 8, "green": 2}
    sent = hall("messages", person="ann")["messages"][2:]
    assert [(m["kind"], m["booking"]) for m in sent] == [
        ("cancelled", 1), ("cancelled", 2)
    ]
    assert hall("cancel_waiting", waiting=1) == refused("unknown_waiting")
    assert hall("unblock", block=1) == refused("unknown_block")


def test_removing_a_joined_room_keeps_its_parts(hall):
    block(hall, "hall")
    book(hall, "blue", 700, 760)
    assert hall("remove_room", room="hall") == OK
    assert set(seats_of(hall)) == {"blue", "red", "green", "wing"}
    assert len(listed(hall, "bookings", "blue")) == 1
    assert book(hall, "blue")["ok"]
