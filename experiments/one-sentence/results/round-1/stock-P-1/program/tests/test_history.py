"""The history itself, for changes no command makes yet."""

from history import History


def test_a_change_to_the_same_value_counts():
    history, kept = History(), {"a": 1}
    history.write(kept, "a", 1)
    history.commit("set")
    assert history.undo() == "set"
    assert kept == {"a": 1}
    assert history.undo() is None


def test_a_change_without_writes_counts():
    history = History()
    history.commit("set")
    assert history.undo() == "set"


def test_several_writes_to_one_key_are_one_change():
    history, kept = History(), {}
    history.write(kept, "a", 1)
    history.write(kept, "a", 2)
    history.commit("set")
    history.undo()
    assert kept == {}


def test_rollback_takes_back_only_what_is_not_committed():
    history, kept = History(), {}
    history.write(kept, "a", 1)
    history.commit("set")
    history.write(kept, "a", 2)
    history.write(kept, "b", 3)
    history.rollback()
    assert kept == {"a": 1}
    assert history.undo() == "set"
    assert kept == {}
