"""The statements send all commands at once, so they cannot show that each is answered before the next is read."""

import json
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_answers_before_the_next_line_is_sent():
    with subprocess.Popen([sys.executable, "main.py"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True) as program:
        watchdog = threading.Timer(10, program.kill)
        watchdog.start()
        try:
            for command in ({"do": "open", "account": "ann"}, {"do": "open", "account": "bob"}):
                program.stdin.write(json.dumps(command) + "\n")
                program.stdin.flush()
                assert json.loads(program.stdout.readline()) == {"ok": True}
        finally:
            watchdog.cancel()
