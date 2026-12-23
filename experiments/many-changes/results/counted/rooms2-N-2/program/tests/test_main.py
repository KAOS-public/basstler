import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).parent.parent / "main.py"


def test_each_command_is_answered_before_the_next_is_read():
    with subprocess.Popen(
            [sys.executable, str(MAIN)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True) as program:
        for expected in ({"ok": True}, {"ok": False, "error": "exists"}):
            program.stdin.write(
                '{"do": "add_room", "room": "blue", "seats": 8}\n')
            program.stdin.flush()
            assert json.loads(program.stdout.readline()) == expected
        program.stdin.close()
        assert program.wait(timeout=10) == 0
