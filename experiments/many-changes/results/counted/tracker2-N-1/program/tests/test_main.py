import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_each_command_is_answered_before_the_next_is_read():
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8",
    ) as process:
        def send(command):
            process.stdin.write(json.dumps(command, ensure_ascii=False) + "\n")
            process.stdin.flush()
            return json.loads(process.stdout.readline())

        assert send({"do": "create", "title": "Tür"}) == {"ok": True, "item": 1}
        assert send({"do": "show", "item": 1})["title"] == "Tür"
        assert send({"do": "nothing"}) == {
            "ok": False, "error": "unknown_command"
        }
        process.stdin.close()
        assert process.wait(timeout=5) == 0
