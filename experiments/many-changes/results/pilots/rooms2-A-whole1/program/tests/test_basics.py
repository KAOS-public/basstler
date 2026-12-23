import json
import subprocess
import sys
from pathlib import Path

from pytest import mark

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_main_answers_each_line_before_reading_the_next():
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        for command, expected in [
            ({"do": "add_room", "room": "blue", "seats": 2}, {"ok": True}),
            ({"do": "nope"}, {"ok": False, "error": "unknown_command"}),
        ]:
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()
        assert process.wait(timeout=10) == 0


def test_book_cancel_and_list(blue):
    assert blue.book(600, 660) == {"booking": 1, "minutes": 60}
    assert blue.book(540, 600) == {"booking": 2, "minutes": 120}
    assert blue.ok("bookings", room="blue")["bookings"][0] == {
        "booking": 2, "start": 540, "end": 600, "person": "ann", "people": 1
    }
    assert blue.ok("cancel", booking=1) == {}
    assert blue.error("cancel", booking=1) == "unknown_booking"
    assert blue.book_error(550, 560) == "taken"


@mark.parametrize("start,end", [(-1, 5), (5, 5), (1.5, 9), ("1", 9)])
def test_bad_times_come_before_unknown_room(client, start, end):
    assert client.book_error(start, end, room="x") == "bad_value"


def test_room_names_are_stripped_and_limited(client):
    client.room("  blue ")
    assert client.error("add_room", room="blue", seats=1) == "exists"
    for name in ("   ", "x" * 13):
        assert client.error("add_room", room=name, seats=1) == "bad_value"
    client.room(" " + "x" * 12 + " ")


def test_rooms_order_and_first(client):
    for name, seats in [("c", 2), ("b", 8), ("a", 2)]:
        client.room(name, seats)
    names = [r["room"] for r in client.ok("rooms")["rooms"]]
    assert names == ["b", "a", "c"]
    assert client.ok("rooms", first=1)["rooms"] == [{"room": "b", "seats": 8}]
    assert client.error("rooms", first=0) == "bad_value"
    assert client.error("bookings", room="x", first=None) == "bad_value"


def test_seats(blue):
    assert blue.book_error(0, 10, people=5) == "too_small"
    assert blue.book_error(0, 10, people=0) == "bad_value"
    assert blue.error("add_room", room="blue", seats=0) == "bad_value"
