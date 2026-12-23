import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).parent.parent / "main.py"


def test_each_command_is_answered_before_the_next_is_read():
    exchanges = [
        ({"do": "open", "account": "ann"}, {"ok": True}),
        ({"do": "deposit", "account": "ann", "amount": 500}, {"ok": True, "balance": 500}),
        ({"do": "nap"}, {"ok": False, "error": "unknown_command"}),
        ({"do": "balance", "account": "ann"}, {"ok": True, "balance": 500}),
    ]
    with subprocess.Popen(
        [sys.executable, str(MAIN)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as process:
        for command, expected in exchanges:
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()
        assert process.stdout.read() == ""
    assert process.returncode == 0
