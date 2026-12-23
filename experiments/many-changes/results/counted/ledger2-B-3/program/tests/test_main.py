import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_each_line_is_answered_before_the_next_is_sent():
    exchanges = [
        ('{"do": "open", "account": "zoë"}', {"ok": True}),
        ("not json", {"ok": False, "error": "unknown_command"}),
        ("", {"ok": False, "error": "unknown_command"}),
        ('{"do": "open", "account": "a", "x": NaN}',
         {"ok": False, "error": "unknown_command"}),
        ("[" * 200000, {"ok": False, "error": "unknown_command"}),
        ('{"do": "deposit", "account": "zoë", "amount": 7}',
         {"ok": True, "balance": 7}),
    ]
    with subprocess.Popen(
        [sys.executable, "main.py"], cwd=ROOT, encoding="utf-8",
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    ) as process:
        for line, answer in exchanges:
            process.stdin.write(line + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == answer
        process.stdin.close()
        assert process.stdout.read() == ""
    assert process.returncode == 0


def test_amounts_have_no_upper_limit():
    huge = "9" * 5000
    lines = [
        '{"do": "open", "account": "ann"}',
        '{"do": "deposit", "account": "ann", "amount": %s}' % huge,
    ]
    done = subprocess.run(
        [sys.executable, "main.py"], cwd=ROOT, input="\n".join(lines) + "\n",
        capture_output=True, encoding="utf-8", timeout=30, check=True,
    )
    assert done.stdout.splitlines()[1] == '{"ok": true, "balance": %s}' % huge
