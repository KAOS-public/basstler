import json
import subprocess
import sys
from pathlib import Path

from helpers import OK, book, refused


def test_program_answers_line_by_line():
    requests = [{"action": "add_room", "room": "r1", "beds": 1, "price": -0},
                {"action": "list_rooms"}, {"action": ["x"]}]
    main = Path(__file__).resolve().parent.parent / "main.py"
    done = subprocess.run([sys.executable, str(main)], capture_output=True, check=True,
                          text=True, input="".join(json.dumps(r) + "\n" for r in requests))
    assert [json.loads(line) for line in done.stdout.splitlines()] == [
        OK, {"ok": True, "rooms": [{"room": "r1", "beds": 1, "price": 0}], "total": 1},
        refused("unknown action")]


def test_fields_are_checked_in_order(ask):
    assert ask("add_room", beds=0) == refused("bad room")
    assert ask("add_room", room="r1", beds=2.0, price="1") == refused("bad beds")
    assert ask("add_room", room="r1", beds=True, price=1) == refused("bad beds")
    assert ask("add_room", room="R1", beds=1, price=1) == refused("bad room")
    assert ask("list_bookings", status="gone", skip=-1) == refused("bad status")
    assert ask("list_rooms", skip=None, limit=0) == refused("bad limit")
    assert book(ask, start="2027-02-29") == refused("bad from")
    assert book(ask, end="2100-01-01") == refused("bad to")


def test_names_and_guests(ask):
    ask("set_guest", guest="  ann   Lee ", phone="555")
    ask("set_guest", guest="Bo")
    ask("set_guest", guest="ANN LEE")
    assert ask("list_guests")["guests"] == [
        {"guest": "ann Lee", "phone": None}, {"guest": "Bo", "phone": None}]
    assert ask("set_guest", guest="   ") == refused("bad guest")
    assert ask("set_guest", guest="a", phone="") == refused("bad phone")


def test_paging(hotel):
    answer = hotel("list_rooms", skip=1, limit=1)
    assert [r["room"] for r in answer["rooms"]] == ["r2"]
    assert answer["total"] == 2
    assert hotel("list_rooms", skip=9)["rooms"] == []
