import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from watching import Watching  # noqa: E402


def test_the_newest_command_comes_first_and_the_giver_is_left_out():
    watching = Watching()
    watching.start(1, "ann")
    watching.start(1, "bob")
    watching.notify([(1, "state")], "bob")
    watching.notify([(1, "title"), (2, "state")], None)
    assert watching.notices("ann") == [{"item": 1, "field": "title"}, {"item": 1, "field": "state"}]
    assert watching.notices("bob") == [{"item": 1, "field": "title"}]


def test_stopping_keeps_what_was_told():
    watching = Watching()
    watching.start(1, "ann")
    watching.notify([(1, "state")], None)
    watching.stop(1, "ann")
    watching.notify([(1, "title")], None)
    assert watching.notices("ann") == [{"item": 1, "field": "state"}]
