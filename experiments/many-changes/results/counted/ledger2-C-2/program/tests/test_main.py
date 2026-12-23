import json
import select
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_each_line_is_answered_before_the_next_is_read():
    with subprocess.Popen([sys.executable, "main.py"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          encoding="utf-8") as program:
        for command, expected in [({"do": "open", "account": "ann"}, {"ok": True}),
                                  ({"do": "balance", "account": "ann"}, {"ok": True, "balance": 0})]:
            program.stdin.write(json.dumps(command) + "\n")
            program.stdin.flush()
            assert select.select([program.stdout], [], [], 10)[0], "no answer"
            assert json.loads(program.stdout.readline()) == expected
        program.stdin.close()


def test_names_are_read_as_utf8_in_any_locale():
    line = json.dumps({"do": "open", "account": "ä" * 12}, ensure_ascii=False) + "\n"
    done = subprocess.run([sys.executable, "main.py"], cwd=ROOT, input=line.encode(), capture_output=True,
                          env={"PYTHONIOENCODING": "latin-1"}, timeout=20)
    assert json.loads(done.stdout) == {"ok": True}


def test_a_refused_batch_changes_nothing_and_the_program_goes_on():
    opening = {"do": "open", "account": "ann"}
    commands = [{"do": "batch", "commands": [opening, opening]}, opening]
    text = "".join(json.dumps(command) + "\n" for command in commands)
    done = subprocess.run([sys.executable, "main.py"], cwd=ROOT, input=text, capture_output=True, encoding="utf-8",
                          timeout=20)
    assert [json.loads(line) for line in done.stdout.splitlines()] == [
        {"ok": False, "error": "exists", "at": 1}, {"ok": True}]
