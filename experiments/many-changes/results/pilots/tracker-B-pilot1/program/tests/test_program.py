import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_each_command_is_answered_before_the_next_is_sent():
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8",
    ) as program:
        def send(command):
            program.stdin.write(json.dumps(command, ensure_ascii=False) + "\n")
            program.stdin.flush()
            return json.loads(program.stdout.readline())

        assert send({"do": "create", "title": "Tür"}) == {"ok": True, "item": 1}
        assert send({"do": "show", "item": 1})["title"] == "Tür"
        program.stdin.close()
        assert program.wait(timeout=10) == 0
