import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tracker import Tracker  # noqa: E402


def test_a_command_added_later_tells_the_watchers_in_the_order_of_the_item_numbers():
    tracker = Tracker()
    for command in ({"do": "add_user", "user": "ann"}, {"do": "create", "title": "a"}, {"do": "create", "title": "b"},
                    {"do": "watch", "item": 2, "user": "ann"}, {"do": "watch", "item": 1, "user": "ann"}):
        tracker.answer(command)

    def rename_all(command):
        for number in (2, 1):
            tracker.items[number]["title"] = "c"
        return {}

    tracker.commands["rename_all"] = rename_all
    tracker.answer({"do": "rename_all"})
    assert tracker.answer({"do": "inbox", "user": "ann"})["notices"] == [{"item": 1, "field": "title"},
                                                                         {"item": 2, "field": "title"}]
