import json
import subprocess
import sys
from pathlib import Path


def run(commands):
    done = subprocess.run([sys.executable, "main.py"], cwd=Path(__file__).parent.parent,
                          input="".join(json.dumps(command) + "\n" for command in commands),
                          capture_output=True, encoding="utf-8", check=True)
    return [json.loads(line) for line in done.stdout.splitlines()]


def test_a_refused_bulk_keeps_the_assignee_to_be_taken_away():
    ann = {"do": "add_user", "user": "ann"}
    unarchive = {"do": "unarchive"}
    answers = run([ann, {"do": "create", "title": "a"}, {"do": "assign", "item": 1, "user": "ann"},
                   {"do": "close", "item": 1}, {"do": "archive", "item": 1}, {"do": "remove_user", "user": "ann"},
                   {"do": "bulk", "items": [1, 9], "change": unarchive}, {**unarchive, "item": 1},
                   {"do": "show", "item": 1}])
    assert answers[-3]["error"] == "unknown_item"
    assert answers[-1]["assignee"] is None
