import json
import subprocess
import sys
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent


def test_a_session_of_commands():
    commands = [
        {"do": "add_room", "room": "blue", "seats": 8},
        {"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"},
        {"do": "cancel", "booking": 1},
        {"do": "bookings", "room": "blue"},
        {"do": "rooms"},
        {"do": ["book"]},
    ]
    text = "".join(json.dumps(c) + "\n" for c in commands)
    done = subprocess.run([sys.executable, "main.py"], cwd=FOLDER, input=text, capture_output=True, text=True, check=True, timeout=20)
    assert [json.loads(line) for line in done.stdout.splitlines()] == [
        {"ok": True},
        {"ok": True, "booking": 1, "minutes": 60},
        {"ok": True},
        {"ok": True, "bookings": []},
        {"ok": True, "rooms": [{"room": "blue", "seats": 8}]},
        {"ok": False, "error": "unknown_command"},
    ]


def test_moving_a_booking():
    commands = [
        {"do": "add_room", "room": "blue", "seats": 8},
        {"do": "add_room", "room": "red", "seats": 8},
        {"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"},
        {"do": "move", "booking": 1, "room": "red", "start": 600, "end": 660},
        {"do": "bookings", "room": "red"},
    ]
    text = "".join(json.dumps(c) + "\n" for c in commands)
    done = subprocess.run([sys.executable, "main.py"], cwd=FOLDER, input=text, capture_output=True, text=True, check=True, timeout=20)
    assert [json.loads(line) for line in done.stdout.splitlines()][3:] == [
        {"ok": True, "minutes": 60},
        {"ok": True, "bookings": [{"booking": 1, "start": 600, "end": 660, "person": "ann", "people": 1}]},
    ]


def test_finding_a_time():
    commands = [
        {"do": "add_room", "room": "blue", "seats": 8},
        {"do": "book", "room": "blue", "start": 0, "end": 540, "person": "ann"},
        {"do": "find", "people": 4, "minutes": 60, "day": 0},
        {"do": "find", "people": 9, "minutes": 60, "day": 0},
    ]
    text = "".join(json.dumps(c) + "\n" for c in commands)
    done = subprocess.run([sys.executable, "main.py"], cwd=FOLDER, input=text, capture_output=True, text=True, check=True, timeout=20)
    assert [json.loads(line) for line in done.stdout.splitlines()][2:] == [
        {"ok": True, "room": "blue", "start": 540},
        {"ok": False, "error": "nothing_free"},
    ]


def test_an_unconfirmed_booking_is_cancelled_in_time():
    commands = [
        {"do": "add_room", "room": "blue", "seats": 8},
        {"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"},
        {"do": "book", "room": "blue", "start": 600, "end": 660, "person": "bob"},
        {"do": "confirm", "booking": 2},
        {"do": "set_confirm", "minutes": 120},
        {"do": "now", "time": 500},
        {"do": "bookings", "room": "blue"},
    ]
    text = "".join(json.dumps(c) + "\n" for c in commands)
    done = subprocess.run([sys.executable, "main.py"], cwd=FOLDER, input=text, capture_output=True, text=True, check=True, timeout=20)
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    assert [b["booking"] for b in answers[-1]["bookings"]] == [2]


def test_renaming_a_person_to_a_name_in_use():
    commands = [
        {"do": "add_room", "room": "blue", "seats": 8},
        {"do": "set_quota", "person": "ann", "minutes": 500},
        {"do": "book", "room": "blue", "start": 540, "end": 600, "person": "ann"},
        {"do": "book", "room": "blue", "start": 600, "end": 660, "person": "anna"},
        {"do": "rename_person", "person": "ann", "name": "anna"},
        {"do": "messages", "person": "anna"},
        {"do": "set_quota", "person": "anna", "minutes": None},
    ]
    text = "".join(json.dumps(c) + "\n" for c in commands)
    done = subprocess.run([sys.executable, "main.py"], cwd=FOLDER, input=text, capture_output=True, text=True, check=True, timeout=20)
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    assert [m["booking"] for m in answers[-2]["messages"]] == [1, 2]
    assert answers[-1] == {"ok": True, "before": 500}
