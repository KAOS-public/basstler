import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_each_line_is_answered_before_the_next_is_sent():
    exchanges = [
        ({"do": "create", "title": "Paint the door"}, {"ok": True, "item": 1}),
        ({"do": "close", "item": 1}, {"ok": True}),
        ({"do": "nope"}, {"ok": False, "error": "unknown_command"}),
    ]
    with subprocess.Popen([sys.executable, str(MAIN)], text=True,
                          stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        for command, answer in exchanges:
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == answer
        process.stdin.close()
        assert process.stdout.read() == ""
    assert process.returncode == 0
