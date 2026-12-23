import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracker import Tracker  # noqa: E402


def test_the_program_answers_line_by_line():
    commands = [{"do": "create", "title": " Paint "}, {"do": "close", "item": 1}, {"do": "list"}]
    done = subprocess.run([sys.executable, "main.py"], cwd=ROOT, encoding="utf-8", capture_output=True, check=True,
                          input="".join(json.dumps(c) + "\n" for c in commands), timeout=20)
    assert [json.loads(line) for line in done.stdout.splitlines()] == [
        {"ok": True, "item": 1},
        {"ok": True},
        {"ok": True, "items": [{"item": 1, "title": "Paint", "state": "done", "priority": 3}]},
    ]


def test_list_keeps_to_its_listed_fields():
    tracker = Tracker()
    tracker.answer({"do": "create", "title": "Paint"})
    tracker.items[1]["extra"] = "x"
    assert tracker.answer({"do": "show", "item": 1})["extra"] == "x"
    assert set(tracker.answer({"do": "list"})["items"][0]) == {"item", "title", "state", "priority"}


def test_changing_a_shown_answer_leaves_the_item():
    tracker = Tracker()
    tracker.answer({"do": "create", "title": "Paint"})
    tracker.answer({"do": "show", "item": 1})["state"] = "done"
    assert tracker.answer({"do": "show", "item": 1})["state"] == "open"


def test_first_is_checked_before_a_listing_command_runs():
    tracker = Tracker()

    def missing(command):
        raise AssertionError("must not run")

    tracker.commands["list"] = missing
    assert tracker.answer({"do": "list", "first": 0}) == {"ok": False, "error": "bad_value"}


def test_a_whole_first_written_as_a_float_is_accepted():
    tracker = Tracker()
    tracker.answer({"do": "create", "title": "Paint"})
    tracker.answer({"do": "create", "title": "Oil"})
    assert len(tracker.answer({"do": "list", "first": 1.0})["items"]) == 1


def test_one_command_changing_several_fields_is_journaled_in_field_order():
    tracker = Tracker()
    tracker.answer({"do": "create", "title": "Paint"})
    tracker.answer({"do": "start", "item": 1})

    def change_several(command):
        tracker.items[1].update(title="Oil", state="done", priority=3)
        tracker.items[1]["added_later"] = ["x"]
        return {}

    tracker.commands["change_several"] = change_several
    tracker.answer({"do": "change_several"})
    assert tracker.answer({"do": "journal", "item": 1})["entries"] == [
        {"field": "added_later", "from": None, "to": ["x"], "by": None},
        {"field": "state", "from": "doing", "to": "done", "by": None},
        {"field": "title", "from": "Paint", "to": "Oil", "by": None},
        {"field": "state", "from": "open", "to": "doing", "by": None},
    ]


def test_a_field_changed_in_place_is_journaled_and_its_entry_stays():
    tracker = Tracker()
    tracker.answer({"do": "create", "title": "Paint"})
    tracker.items[1]["tags"] = []

    def tag(command):
        tracker.items[1]["tags"].append(command["tag"])
        return {}

    tracker.commands["tag"] = tag
    tracker.answer({"do": "tag", "tag": "a"})
    tracker.answer({"do": "tag", "tag": "b"})
    assert tracker.answer({"do": "journal", "item": 1})["entries"] == [
        {"field": "tags", "from": ["a"], "to": ["a", "b"], "by": None},
        {"field": "tags", "from": [], "to": ["a"], "by": None},
    ]


def test_a_very_long_chain_of_blockers_is_searched_for_cycles():
    tracker = Tracker()
    length = 1500
    for _ in range(length):
        tracker.answer({"do": "create", "title": "Paint"})
    for number in range(1, length):
        assert tracker.answer({"do": "block", "item": number + 1, "blocker": number}) == {"ok": True}
    assert tracker.answer({"do": "block", "item": 1, "blocker": length}) == {"ok": False, "error": "cycle"}
