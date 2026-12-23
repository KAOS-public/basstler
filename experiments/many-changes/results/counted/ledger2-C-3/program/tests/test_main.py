import json
import select
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_each_answer_is_written_before_the_next_line_is_read():
    with subprocess.Popen([sys.executable, MAIN], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as program:
        for expected in ({"ok": True}, {"ok": False, "error": "exists"}):
            program.stdin.write('{"do": "open", "account": "ann"}\n')
            program.stdin.flush()
            assert select.select([program.stdout], [], [], 10)[0], "no answer while standard input is open"
            assert json.loads(program.stdout.readline()) == expected
        program.stdin.close()
