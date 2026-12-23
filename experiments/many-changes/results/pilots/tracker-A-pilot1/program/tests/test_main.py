import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).parent.parent / "main.py"


def test_each_command_is_answered_before_the_next_is_sent():
    with subprocess.Popen([sys.executable, str(MAIN)], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as program:
        def ask(command):
            program.stdin.write(json.dumps(command) + "\n")
            program.stdin.flush()
            return json.loads(program.stdout.readline())

        assert ask({"do": "create", "title": "a"}) == {"ok": True, "item": 1}
        assert ask({"do": "close", "item": 1}) == {"ok": True}
        program.stdin.close()
        assert program.wait(timeout=10) == 0
