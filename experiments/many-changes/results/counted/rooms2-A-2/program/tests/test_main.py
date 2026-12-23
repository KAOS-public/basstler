import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_each_command_is_answered_before_the_next_is_read():
    commands = [
        ({"do": "add_room", "room": "blue", "seats": 8},
         {"ok": True}),
        ({"do": "bookings", "room": "blue"}, {"ok": True, "bookings": []}),
    ]
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as process:
        for command, expected in commands:
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()
        assert process.wait(timeout=10) == 0
