import json
import select
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_each_command_is_answered_before_the_next_is_sent():
    exchanges = [
        ({"do": "open", "account": "zoë"}, {"ok": True}),
        ({"do": "deposit", "account": "zoë", "amount": 7}, {"ok": True, "balance": 7}),
        ({"do": "nothing"}, {"ok": False, "error": "unknown_command"}),
    ]
    with subprocess.Popen(
        [sys.executable, str(MAIN)], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as process:
        for command, expected in exchanges:
            line = json.dumps(command, ensure_ascii=False) + "\n"
            process.stdin.write(line.encode("utf-8"))
            process.stdin.flush()
            ready, _, _ = select.select([process.stdout], [], [], 10)
            if not ready:
                process.kill()
            assert ready, "no answer"
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()
        assert process.wait(timeout=10) == 0
