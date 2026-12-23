import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).parent.parent / "main.py"


def test_each_line_is_answered_before_the_next_is_sent():
    add_blue = {"do": "add_room", "room": "blue", "seats": 8}
    exchanges = [
        (add_blue, {"ok": True}),
        (add_blue, {"ok": False, "error": "exists"}),
        ({"do": "bookings", "room": "blue"}, {"ok": True, "bookings": []}),
    ]
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as program:
        for command, expected in exchanges:
            program.stdin.write(json.dumps(command) + "\n")
            program.stdin.flush()
            assert json.loads(program.stdout.readline()) == expected
        program.stdin.close()
        assert program.stdout.read() == ""
    assert program.returncode == 0
