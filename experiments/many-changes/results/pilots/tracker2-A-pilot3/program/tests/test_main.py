import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).parent.parent / "main.py"


def ask(process, command):
    process.stdin.write(json.dumps(command, ensure_ascii=False) + "\n")
    process.stdin.flush()
    return json.loads(process.stdout.readline())


def test_each_line_is_answered_before_the_next_is_read():
    with subprocess.Popen([sys.executable, str(MAIN)], text=True,
                          encoding="utf-8", stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        assert ask(process, {"do": "create", "title": "Tür"}) == {
            "ok": True, "item": 1}
        assert ask(process, {"do": "show", "item": 1})["title"] == "Tür"
        process.stdin.close()
        assert process.stdout.read() == ""
    assert process.returncode == 0
