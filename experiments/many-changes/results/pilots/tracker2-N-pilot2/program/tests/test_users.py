import pytest

from helpers import refused, run


def add_user(tracker, name):
    return tracker.handle({"do": "add_user", "user": name})


def assignee(tracker):
    return run(tracker, "show")["assignee"]


@pytest.fixture
def with_ann(tracker):
    add_user(tracker, "ann")
    return tracker


def test_item_starts_with_nobody(tracker):
    assert assignee(tracker) is None


def test_assign_and_unassign_are_journalled(with_ann):
    assert run(with_ann, "assign", user="ann") == {"ok": True}
    assert assignee(with_ann) == "ann"
    assert run(with_ann, "assign", user=None) == {"ok": True}
    assert assignee(with_ann) is None
    assert run(with_ann, "journal")["entries"] == [
        {"field": "assignee", "from": "ann", "to": None, "by": None},
        {"field": "assignee", "from": None, "to": "ann", "by": None},
    ]


def test_blanks_around_a_name_are_dropped(tracker):
    assert add_user(tracker, " ann\t") == {"ok": True}
    assert run(tracker, "assign", user="  ann ") == {"ok": True}
    assert assignee(tracker) == "ann"


@pytest.mark.parametrize("name", ["ann", " ann "])
def test_name_in_use_is_refused(with_ann, name):
    assert add_user(with_ann, name) == refused("exists")


def test_case_tells_users_apart(with_ann):
    assert run(with_ann, "assign", user="Ann") == refused("unknown_user")
    assert add_user(with_ann, "Ann") == {"ok": True}


def test_added_name_may_have_12_characters(tracker):
    assert add_user(tracker, f"  {'a' * 12}  ") == {"ok": True}


@pytest.mark.parametrize("name", ["", " \t ", "a" * 13])
def test_bad_name_is_refused(tracker, name):
    assert add_user(tracker, name) == refused("bad_value")


@pytest.mark.parametrize("name", ["bob", "", "a" * 13])
def test_unknown_user_changes_nothing(with_ann, name):
    run(with_ann, "assign", user="ann")
    assert run(with_ann, "assign", user=name) == refused("unknown_user")
    assert assignee(with_ann) == "ann"
    assert len(run(with_ann, "journal")["entries"]) == 1


@pytest.mark.parametrize("user", ["bob", None])
def test_unknown_item_comes_before_unknown_user(tracker, user):
    assert run(tracker, "assign", 9, user=user) == refused("unknown_item")
