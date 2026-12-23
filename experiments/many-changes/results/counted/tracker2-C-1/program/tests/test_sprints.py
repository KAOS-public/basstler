import json
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(*commands):
    given = "".join(json.dumps(command) + "\n" for command in commands)
    done = subprocess.run([sys.executable, str(MAIN)], input=given, capture_output=True, text=True, check=True)
    return [json.loads(line) for line in done.stdout.splitlines()]


def test_a_sprint_has_items_hours_and_progress():
    answers = run({"do": "add_sprint", "sprint": "may", "capacity": 40}, {"do": "create", "title": "a"},
                  {"do": "set_estimate", "item": 1, "hours": 4}, {"do": "plan", "item": 1, "sprint": "may"},
                  {"do": "sprint", "sprint": "may"})
    assert answers[-1] == {"ok": True, "items": [{"item": 1, "title": "a", "state": "open", "priority": 3}],
                           "hours": 4, "progress": 0}


def test_a_full_sprint_takes_no_more():
    answers = run({"do": "add_sprint", "sprint": "may", "capacity": 3}, {"do": "create", "title": "a"},
                  {"do": "set_estimate", "item": 1, "hours": 4}, {"do": "plan", "item": 1, "sprint": "may"})
    assert answers[-1] == {"ok": False, "error": "sprint_full"}


def test_a_closed_sprint_keeps_only_its_done_items():
    answers = run({"do": "add_sprint", "sprint": "may", "capacity": 3}, {"do": "add_sprint", "sprint": "june", "capacity": 3},
                  {"do": "create", "title": "a"}, {"do": "create", "title": "b"},
                  {"do": "plan", "item": 1, "sprint": "may"}, {"do": "plan", "item": 2, "sprint": "may"},
                  {"do": "close", "item": 2}, {"do": "close_sprint", "sprint": "may", "into": "june"},
                  {"do": "show", "item": 1}, {"do": "show", "item": 2}, {"do": "plan", "item": 1, "sprint": "may"})
    assert [answers[8]["sprint"], answers[9]["sprint"]] == ["june", "may"]
    assert answers[-1] == {"ok": False, "error": "unknown_sprint"}
