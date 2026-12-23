import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_each_line_is_answered_before_the_next_is_sent():
    with subprocess.Popen([sys.executable, str(MAIN)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as program:
        def send(command):
            program.stdin.write(json.dumps(command) + "\n")
            program.stdin.flush()
            return json.loads(program.stdout.readline())

        assert send({"do": "add_room", "room": "blue",
                     "seats": 8}) == {"ok": True}
        assert send({"do": "bookings", "room": "blue"}) == {"ok": True,
                                                            "bookings": []}
        program.stdin.close()
        assert program.wait(timeout=5) == 0
