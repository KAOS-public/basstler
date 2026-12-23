import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_each_command_is_answered_before_the_next_is_sent():
    with subprocess.Popen(
        [sys.executable, str(MAIN)], text=True,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    ) as process:
        def ask(command):
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            return json.loads(process.stdout.readline())

        assert ask({"do": "create", "title": "Tür"}) == {"ok": True, "item": 1}
        assert ask({"do": "show", "item": 1})["title"] == "Tür"
        assert ask({"do": "nope"}) == {"ok": False, "error": "unknown_command"}
        process.stdin.close()
        assert process.wait(timeout=10) == 0
