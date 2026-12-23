import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_each_command_is_answered_before_the_next_is_sent():
    with subprocess.Popen([sys.executable, "main.py"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True) as program:
        for number in (1, 2):
            program.stdin.write(json.dumps({"do": "create", "title": "a"}) + "\n")
            program.stdin.flush()
            assert json.loads(program.stdout.readline()) == {"ok": True, "item": number}
        program.stdin.close()
