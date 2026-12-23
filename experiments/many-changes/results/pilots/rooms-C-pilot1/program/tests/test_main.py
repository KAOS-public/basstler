import json
import select
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_answers_each_command_before_the_next_is_sent():
    with subprocess.Popen([sys.executable, "main.py"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as program:
        try:
            for expected in ({"ok": True}, {"ok": False, "error": "exists"}):
                program.stdin.write('{"do": "add_room", "room": "blue", "seats": 8}\n')
                program.stdin.flush()
                assert select.select([program.stdout], [], [], 10)[0], "no answer"
                assert json.loads(program.stdout.readline()) == expected
        finally:
            program.kill()
