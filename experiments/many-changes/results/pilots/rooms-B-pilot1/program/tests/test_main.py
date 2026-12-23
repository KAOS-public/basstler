import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_each_line_is_answered_before_the_next_is_sent():
    with subprocess.Popen([sys.executable, str(MAIN)], text=True,
                          stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as program:
        for expected in ({"ok": True}, {"ok": False, "error": "exists"}):
            program.stdin.write('{"do": "add_room", "room": "blue", "seats": 8}\n')
            program.stdin.flush()
            assert json.loads(program.stdout.readline()) == expected
        program.stdin.close()
        assert program.wait(timeout=10) == 0
