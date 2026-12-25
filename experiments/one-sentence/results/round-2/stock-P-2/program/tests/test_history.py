from history import History


def test_commit_without_writes_is_a_change():
    history = History()
    history.commit("set")
    assert history.undo() == "set"
    assert history.undo() is None


def test_undo_restores_all_writes_of_one_change():
    history, table = History(), {"kept": 1}
    history.write(table, "kept", 1)
    history.write(table, "kept", 2)
    history.write(table, "new", 3)
    history.write(table, "new", 4)
    history.commit("set")
    assert history.undo() == "set"
    assert table == {"kept": 1}


def test_rollback_takes_back_only_uncommitted_writes():
    history, table = History(), {}
    history.write(table, "kept", 1)
    history.commit("first")
    history.write(table, "kept", 2)
    history.write(table, "new", 3)
    history.rollback()
    assert table == {"kept": 1}
    assert history.undo() == "first"
    assert table == {}
    assert history.undo() is None


def test_redo_brings_back_all_writes_of_one_change():
    history, table = History(), {"kept": 1}
    history.write(table, "kept", 2)
    history.write(table, "new", 3)
    history.write(table, "new", 4)
    history.commit("set")
    for _ in range(2):
        assert history.undo() == "set"
        assert table == {"kept": 1}
        assert history.redo() == "set"
        assert table == {"kept": 2, "new": 4}
    assert history.redo() is None


def test_commit_ends_redo_but_rollback_does_not():
    history, table = History(), {}
    history.write(table, "key", 1)
    history.commit("first")
    history.undo()
    history.write(table, "other", 2)
    history.rollback()
    assert history.redo() == "first"
    history.undo()
    history.commit("second")
    assert history.redo() is None
    assert table == {}
