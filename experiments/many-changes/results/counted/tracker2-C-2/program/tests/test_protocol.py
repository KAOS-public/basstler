"""What the statement cases cannot show: answers arrive while the input is still open."""

import json
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_each_command_is_answered_before_the_next_is_sent():
    with subprocess.Popen([sys.executable, "main.py"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          encoding="utf-8") as program:
        watchdog = threading.Timer(10, program.kill)
        watchdog.start()
        try:
            for number in (1, 2):
                program.stdin.write(json.dumps({"do": "create", "title": "Tür"}, ensure_ascii=False) + "\n")
                program.stdin.flush()
                assert json.loads(program.stdout.readline()) == {"ok": True, "item": number}
        finally:
            watchdog.cancel()
            program.stdin.close()
