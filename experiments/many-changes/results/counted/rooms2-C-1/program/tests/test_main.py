import json
import select
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_each_answer_comes_before_the_next_command_is_read():
    with subprocess.Popen([sys.executable, "main.py"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as program:
        for expected in ({"ok": True}, {"ok": False, "error": "exists"}):
            program.stdin.write(json.dumps({"do": "add_room", "room": "blue", "seats": 8}) + "\n")
            program.stdin.flush()
            ready, _, _ = select.select([program.stdout], [], [], 10)
            assert ready, "no answer while the input is still open"
            assert json.loads(program.stdout.readline()) == expected
        program.stdin.close()
