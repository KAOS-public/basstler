import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).parent.parent / "main.py"


def test_each_command_is_answered_before_the_next_is_sent():
    exchanges = [
        ({"do": "add_room", "room": "blue", "seats": 8}, {"ok": True}),
        ({"do": "add_room", "room": "blue", "seats": 8},
         {"ok": False, "error": "exists"}),
        ({"do": "bookings", "room": "blue"}, {"ok": True, "bookings": []}),
    ]
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as program:
        for command, expected in exchanges:
            program.stdin.write(json.dumps(command) + "\n")
            program.stdin.flush()
            assert json.loads(program.stdout.readline()) == expected
    assert program.returncode == 0
