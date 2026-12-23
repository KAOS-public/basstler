import pytest
from conftest import OK, refused

DAY = 1440


@pytest.fixture
def hall(send):
    """hall consists of blue and red; green stands alone."""
    for room, seats in [("blue", 8), ("red", 4), ("green", 2)]:
        send("add_room", room=room, seats=seats)
    assert join(send) == OK


def join(send, room="hall", parts=("blue", "red")):
    return send("join", room=room, parts=list(parts))


def book(send, room, start=600, end=660, person="ann", **fields):
    return send("book", room=room, start=start, end=end, person=person,
                **fields)


def block(send, room, start=600, end=660):
    return send("block", room=room, start=start, end=end)


def listed(send, do, room):
    return send(do, room=room)[do]


def free(send, room):
    return [(f["start"], f["end"]) for f in listed(send, "free", room)]


def test_seats_are_the_sum_and_gap_is_zero(send, hall):
    assert {"room": "hall", "seats": 12} in send("rooms")["rooms"]
    assert send("set_gap", room="hall", minutes=5) == {"ok": True, "before": 0}
    assert book(send, "hall", people=13) == refused("too_small")
    assert book(send, "hall", people=12)["ok"]


def test_name_is_stripped_and_repeated_parts_count_once(send, hall):
    assert join(send, " wide ", ["blue", "green", "blue"]) == OK
    assert {"room": "wide", "seats": 10} in send("rooms")["rooms"]


@pytest.mark.parametrize("parts", [
    None, "blue", 2, {}, [], ["blue"], ["blue", "blue"], ["blue", 1],
    ["blue", ["red"]], ["hall", "green"], ["nowhere", "hall"]])
def test_bad_parts(send, hall, parts):
    assert send("join", room="wide", parts=parts) == refused("bad_value")
    assert len(send("rooms")["rooms"]) == 4


def test_parts_are_required(send, hall):
    assert send("join", room="wide") == refused("bad_value")


def test_other_errors_and_their_order(send, hall):
    assert join(send, "", ["blue", "red"]) == refused("bad_value")
    assert join(send, "hall", ["blue", "no"]) == refused("unknown_room")
    assert join(send, "hall") == refused("exists")
    assert join(send, "blue") == refused("exists")
    assert send("add_room", room="hall", seats=1) == refused("exists")


@pytest.mark.parametrize("first, second", [
    ("hall", "hall"), ("hall", "blue"), ("red", "hall"), ("hall", "wide"),
    ("wide", "red")])
def test_rooms_in_each_others_way(send, hall, first, second):
    join(send, "wide", ["red", "green"])
    book(send, first)
    assert book(send, second) == refused("taken")
    assert free(send, second) == [(0, 600), (660, DAY)]


@pytest.mark.parametrize("first, second", [
    ("blue", "red"), ("blue", "wide"), ("green", "hall")])
def test_rooms_not_in_each_others_way(send, hall, first, second):
    join(send, "wide", ["red", "green"])
    book(send, first)
    block(send, first, 700, 800)
    assert book(send, second)["ok"]
    assert book(send, second, 700, 800)["ok"]


@pytest.mark.parametrize("gapped", ["blue", "hall"])
@pytest.mark.parametrize("first, second", [("blue", "hall"), ("hall", "blue")])
def test_larger_gap_is_kept(send, hall, gapped, first, second):
    send("set_gap", room=gapped, minutes=15)
    book(send, first)
    assert free(send, second) == [(0, 585), (675, DAY)]
    assert book(send, second, 674, 700) == refused("taken")
    assert book(send, second, 500, 586) == refused("taken")
    assert book(send, second, 675, 700)["ok"]


def test_lists_show_only_the_exact_room(send, hall):
    book(send, "hall")
    book(send, "blue", person="bo", wait=True)
    block(send, "red", 0, 60)
    for room, counts in [("hall", (1, 0, 0)), ("blue", (0, 1, 0)),
                         ("red", (0, 0, 1))]:
        assert tuple(len(listed(send, do, room))
                     for do in ("bookings", "waiting", "blocks")) == counts


@pytest.mark.parametrize("blocked, other", [
    ("hall", "blue"), ("red", "hall")])
def test_block_counts_for_rooms_in_its_way(send, hall, blocked, other):
    block(send, blocked)
    assert book(send, other) == refused("blocked")
    assert free(send, other) == [(0, 600), (660, DAY)]


def test_block_made_before_joining_counts(send, hall):
    block(send, "green")
    join(send, "wide", ["red", "green"])
    assert book(send, "wide") == refused("blocked")


def test_block_cancels_bookings_of_rooms_in_its_way(send, hall):
    book(send, "blue")
    book(send, "red")
    book(send, "green")
    block(send, "hall")
    assert listed(send, "bookings", "blue") == []
    assert listed(send, "bookings", "red") == []
    assert len(listed(send, "bookings", "green")) == 1
    send("unblock", block=1)
    book(send, "hall")
    block(send, "red")
    assert listed(send, "bookings", "hall") == []


def test_series_is_refused_as_a_whole(send, hall):
    book(send, "blue", DAY, DAY + 10)
    series = dict(room="hall", start=0, end=10, person="bo", every=1, times=3)
    assert send("book_series", **series) == refused("taken")
    block(send, "red", 2 * DAY, 2 * DAY + 10)
    assert send("book_series", **series) == refused("blocked")
    assert listed(send, "bookings", "hall") == []


def test_move_and_swap(send, hall):
    book(send, "blue")
    book(send, "green", 700, 760)
    assert send("move", booking=2, room="hall", start=600,
                end=660) == refused("taken")
    assert send("move", booking=1, room="hall", start=610, end=670)["ok"]
    assert send("swap", first=1, second=2)["ok"]
    assert len(listed(send, "bookings", "hall")) == 1


def test_swap_checks_the_two_new_places_against_each_other(send, hall):
    book(send, "red", 600, 660)
    book(send, "hall", 670, 700)
    send("set_gap", room="red", minutes=30)
    assert send("swap", first=1, second=2) == refused("taken")


def test_waiting_request_is_booked_when_the_way_is_free(send, hall):
    book(send, "blue")
    assert book(send, "hall", wait=True) == {"ok": True, "waiting": 1}
    send("cancel", booking=1)
    assert len(listed(send, "bookings", "hall")) == 1


def test_find_respects_parts(send, hall):
    book(send, "red", 0, 100)
    assert send("find", people=12, minutes=60) == {
        "ok": True, "room": "hall", "start": 100}


def test_removing_a_part_removes_the_joined_rooms(send, hall):
    join(send, "wide", ["red", "green"])
    book(send, "hall")
    book(send, "wide", 700, 760)
    book(send, "green", 700, 760, person="bo", wait=True)
    block(send, "hall", 0, 60)
    assert send("remove_room", room="red") == OK
    assert [r["room"] for r in send("rooms")["rooms"]] == ["blue", "green"]
    sent = send("messages", person="ann")["messages"]
    assert [(m["kind"], m["booking"]) for m in sent[2:]] == [
        ("cancelled", 1), ("cancelled", 2)]
    assert send("unblock", block=1) == refused("unknown_block")
    assert len(listed(send, "bookings", "green")) == 1


def test_removing_a_joined_room_keeps_its_parts(send, hall):
    book(send, "hall")
    book(send, "blue", person="bo", wait=True)
    assert send("remove_room", room="hall") == OK
    assert len(send("rooms")["rooms"]) == 3
    assert len(listed(send, "bookings", "blue")) == 1


@pytest.mark.parametrize("gapped", ["hall", "red"])
def test_blocks_of_joined_rooms_keep_the_larger_gap(send, hall, gapped):
    send("set_gap", room=gapped, minutes=15)
    block(send, "red", 600, 660)
    assert book(send, "hall", 660, 700) == refused("blocked")
    assert free(send, "hall") == [(0, 585), (675, DAY)]
