import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).parent.parent / "main.py"


def test_each_command_is_answered_before_the_next_is_read():
    exchanges = [
        ({"do": "open", "account": "ann"}, {"ok": True}),
        ({"do": "deposit", "account": "ann", "amount": 500},
         {"ok": True, "balance": 500}),
        ({"do": "nothing"}, {"ok": False, "error": "unknown_command"}),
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
