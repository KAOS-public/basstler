import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parents[1] / "main.py"


def test_each_line_is_answered_before_the_next_is_sent():
    exchanges = [
        ({"do": "open", "account": "ann"}, {"ok": True}),
        ({"do": "deposit", "account": "ann", "amount": 7}, {"ok": True, "balance": 7}),
        ({"do": "nope"}, {"ok": False, "error": "unknown_command"}),
    ]
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        for request, expected in exchanges:
            process.stdin.write(json.dumps(request) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()
        assert process.wait(timeout=5) == 0
