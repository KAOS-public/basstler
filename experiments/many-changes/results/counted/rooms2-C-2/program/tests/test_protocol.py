import json
import select
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_each_answer_is_written_before_the_next_line_is_read():
    program = subprocess.Popen([sys.executable, "main.py"], cwd=ROOT, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, text=True)
    try:
        for expected in ({"ok": True}, {"ok": False, "error": "exists"}):
            program.stdin.write(json.dumps({"do": "add_room", "room": "blue", "seats": 8}) + "\n")
            program.stdin.flush()
            assert select.select([program.stdout], [], [], 10)[0], "no answer arrived"
            assert json.loads(program.stdout.readline()) == expected
    finally:
        program.stdin.close()
        program.wait(timeout=10)
