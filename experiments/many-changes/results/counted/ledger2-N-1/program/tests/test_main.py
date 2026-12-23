import json
import subprocess
import sys
import threading
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def ask(process, command):
    process.stdin.write(json.dumps(command) + "\n")
    process.stdin.flush()
    return json.loads(process.stdout.readline())


def test_each_command_is_answered_before_the_next_is_sent():
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        # A missing flush would block readline; the kill turns that into a failure.
        watchdog = threading.Timer(10, process.kill)
        watchdog.start()
        opened = ask(process, {"do": "open", "account": "ann"})
        balance = ask(process, {"do": "balance", "account": "ann"})
        process.stdin.close()
        watchdog.cancel()
    assert opened == {"ok": True}
    assert balance == {"ok": True, "balance": 0}
    assert process.returncode == 0
