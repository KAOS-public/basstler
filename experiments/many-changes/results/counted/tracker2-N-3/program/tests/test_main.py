import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).parent.parent / "main.py"


def test_each_command_is_answered_before_the_next_is_sent():
    with subprocess.Popen(
            [sys.executable, str(MAIN)], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True) as process:
        def ask(command):
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            return json.loads(process.stdout.readline())

        assert ask({"do": "create", "title": "a"}) == {"ok": True, "item": 1}
        assert ask({"do": "close", "item": 1}) == {"ok": True}
        process.stdin.close()
        assert process.stdout.read() == ""
    assert process.returncode == 0
