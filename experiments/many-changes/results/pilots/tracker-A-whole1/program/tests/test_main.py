import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).parent.parent / "main.py"


def test_answers_each_line_before_reading_the_next():
    with subprocess.Popen([sys.executable, MAIN], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as process:
        for command, answer in [
            ({"do": "create", "title": " Paint "}, {"ok": True, "item": 1}),
            ({"do": "fly"}, {"ok": False, "error": "unknown_command"}),
        ]:
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == answer
        process.stdin.close()
    assert process.returncode == 0
