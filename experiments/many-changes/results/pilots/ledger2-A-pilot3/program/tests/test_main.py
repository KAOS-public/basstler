import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).parent.parent / "main.py"


def test_each_line_is_answered_before_the_next_is_sent():
    exchanges = [
        ({"do": "open", "account": "zoë"}, {"ok": True}),
        ({"do": "deposit", "account": "zoë", "amount": 5}, {"ok": True, "balance": 5}),
        ({"do": "nope"}, {"ok": False, "error": "unknown_command"}),
    ]
    with subprocess.Popen(
        [sys.executable, str(MAIN)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        encoding="utf-8",
    ) as process:
        for request, expected in exchanges:
            process.stdin.write(json.dumps(request, ensure_ascii=False) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()
        assert process.stdout.read() == ""
    assert process.returncode == 0
