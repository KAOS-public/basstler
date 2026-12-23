import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_each_line_is_answered_before_the_next_is_sent():
    exchanges = [
        ({"do": "open", "account": "ann"}, {"ok": True}),
        ({"do": "deposit", "account": "ann", "amount": 7}, {"ok": True, "balance": 7}),
        ({"do": "nope"}, {"ok": False, "error": "unknown_command"}),
    ]
    with subprocess.Popen(
        [sys.executable, str(MAIN)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as process:
        for request, expected in exchanges:
            print(json.dumps(request), file=process.stdin, flush=True)
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()
        assert process.stdout.read() == ""
    assert process.returncode == 0


def test_amounts_and_balances_have_no_upper_limit():
    digits = "9" * 5000
    lines = (
        '{"do": "open", "account": "ann"}\n'
        f'{{"do": "deposit", "account": "ann", "amount": {digits}}}\n'
    )
    run = subprocess.run(
        [sys.executable, str(MAIN)], input=lines, capture_output=True, text=True, check=True
    )
    assert run.stdout.splitlines()[1] == f'{{"ok": true, "balance": {digits}}}'
