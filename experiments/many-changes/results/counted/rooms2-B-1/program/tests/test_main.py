import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def test_answers_each_line_before_the_next_is_sent():
    with subprocess.Popen([sys.executable, str(MAIN)], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        for request, expected in [
            ({"do": "add_room", "room": "blue", "seats": 8}, {"ok": True}),
            ({"do": "nope"}, {"ok": False, "error": "unknown_command"}),
        ]:
            process.stdin.write(json.dumps(request) + "\n")
            process.stdin.flush()
            assert json.loads(process.stdout.readline()) == expected
        process.stdin.close()
        assert process.wait(timeout=10) == 0
