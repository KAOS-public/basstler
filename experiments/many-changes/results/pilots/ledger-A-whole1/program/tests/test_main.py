import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).parent.parent / "main.py"


def test_each_command_is_answered_before_the_next_is_read():
    with subprocess.Popen([sys.executable, str(MAIN)], text=True,
                          stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        for command, answer in [
            ({"do": "open", "account": "ann"}, {"ok": True}),
            ({"do": "balance", "account": "ann"}, {"ok": True, "balance": 0}),
        ]:
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == answer
        process.stdin.close()
    assert process.returncode == 0
