import json
import random
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def hall(blue):
    blue.ok("add_room", room="red", seats=4)
    blue.ok("join", room="hall", parts=["blue", "red"])
    return blue


def test_join_rules(hall):
    assert hall.ok("rooms")["rooms"][-1] == {"room": "hall", "seats": 12}
    assert hall.error("join", room="x", parts=["red", "red"]) == "bad_value"
    assert hall.error("join", room="x", parts=["hall", "none"]) == "bad_value"
    assert hall.error("join", room="x", parts=["red", "none"]) == "unknown_room"
    assert hall.error("join", room="red", parts=["red", "blue"]) == "exists"


def test_joined_rooms_are_in_each_others_way(hall):
    hall.book(room="hall")
    assert hall.book(room="red")["error"] == "taken"
    assert hall.ok("bookings", room="red") == {"bookings": []}
    hall.ok("set_gap", room="red", minutes=10)
    assert hall.book(605, 660, room="red")["error"] == "taken"
    assert hall.book(605, 660, room="blue")["ok"]
    hall.ok("block", room="blue", start=0, end=1440)
    assert hall.book(700, 760, room="hall")["error"] == "blocked"
    assert hall.ok("bookings", room="hall") == {"bookings": []}


def test_remove_part_removes_joined_room(hall):
    hall.book(room="hall")
    hall.book(700, 760, room="blue")
    hall.book(700, 760, room="blue", wait=True)
    hall.ok("block", room="red", start=2000, end=2100)
    hall.ok("remove_room", room="red")
    assert [r["room"] for r in hall.ok("rooms")["rooms"]] == ["blue"]
    assert hall.ok("messages", person="ann")["messages"][-1]["room"] == "hall"
    assert hall.error("unblock", block=1) == "unknown_block"
    hall.ok("add_room", room="red", seats=1)
    assert hall.ok("bookings", room="red") == {"bookings": []}


def test_usage_and_plan(hall):
    hall.book(room="hall")
    hall.book(600, 630, room="red")
    hall.book(600, 630, room="blue")
    assert hall.ok("usage", week=0)["rooms"] == [
        {"room": "red", "minutes": 90},
        {"room": "blue", "minutes": 90},
        {"room": "hall", "minutes": 60},
    ]
    assert [b["room"] for b in hall.ok("plan", day=0)["bookings"]] == [
        "hall", "red", "blue"]


def test_find(hall):
    hall.ok("set_hours", open=480, close=600)
    assert hall.ok("find", people=1, minutes=60, day=0) == {
        "room": "red", "start": 480}
    assert hall.ok("find", people=9, minutes=60, day=0)["room"] == "hall"
    assert hall.error("find", people=13, minutes=60, day=0) == "nothing_free"
    assert hall.error("find", people=1, minutes=121, day=0) == "nothing_free"


def test_rename_merges_persons(blue):
    blue.ok("set_quota", person="ann", minutes=500)
    blue.ok("set_quota", person="bob", minutes=120)
    blue.book(540, 600, person="bob")
    blue.book(600, 660, person="ann")
    blue.ok("rename_person", person="ann", name="bob")
    assert [m["booking"] for m in blue.ok("messages", person="bob")["messages"]] == [1, 2]
    assert blue.ok("messages", person="ann") == {"messages": []}
    assert blue.book(700, 701, person="bob")["error"] == "over_quota"
    blue.ok("rename_person", person="bob", name="bob")
    blue.ok("rename_person", person="bob", name="cat")
    assert blue.book(700, 701, person="cat")["error"] == "over_quota"


@pytest.mark.parametrize("seed", range(20))
def test_free_agrees_with_book(hall, seed):
    """A short stretch can be booked exactly when `free` contains it."""
    chance = random.Random(seed)
    hall.ok("set_hours", open=10, close=200)
    for room in ("blue", "red", "hall"):
        hall.ok("set_gap", room=room, minutes=chance.randrange(8))
    for _ in range(6):
        start = chance.randrange(200)
        hall.book(start, start + chance.randrange(1, 20),
                  room=chance.choice(["blue", "red", "hall"]))
    start = chance.randrange(200)
    hall("block", room=chance.choice(["blue", "red", "hall"]),
         start=start, end=start + 15)
    hall.ok("now", time=chance.randrange(60))

    for room in ("blue", "red", "hall"):
        free = hall.ok("free", room=room, day=0)["free"]
        for minute in range(210):
            expected = any(f["start"] <= minute < f["end"] for f in free)
            answer = hall.book(minute, minute + 1, room=room)
            assert answer["ok"] == expected, (room, minute)
            if answer["ok"]:
                hall.ok("cancel", booking=answer["booking"])


def test_program_answers_each_line_before_reading_the_next():
    main = Path(__file__).resolve().parent.parent / "main.py"
    with subprocess.Popen([sys.executable, str(main)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as process:
        for command, answer in [
            ({"do": "add_room", "room": "blue", "seats": 1}, {"ok": True}),
            ({"do": "nothing"}, {"ok": False, "error": "unknown_command"}),
        ]:
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == answer
        process.stdin.close()
