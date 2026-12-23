import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_each_line_is_answered_before_the_next_is_read():
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        for command, expected in (
            ({"do": "add_room", "room": "blue", "seats": 2}, {"ok": True}),
            ({"do": "nope"}, {"ok": False, "error": "unknown_command"}),
        ):
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()
    assert process.returncode == 0
