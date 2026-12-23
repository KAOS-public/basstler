import pytest
from conftest import refused


@pytest.fixture
def item_and_user(run):
    run("create", title="a")
    run("add_user", user="ann")


def assignee(run):
    return run("show", item=1)["assignee"]


def test_add_user_refuses_a_name_in_use(run):
    assert run("add_user", user="ann") == {"ok": True}
    assert run("add_user", user="ann") == refused("exists")
    assert run("add_user", user=" ann\t") == refused("exists")


def test_case_of_user_names_counts(run):
    run("add_user", user="ann")
    assert run("add_user", user="Ann") == {"ok": True}


@pytest.mark.parametrize("name", ["", " \t", "a" * 13])
def test_add_user_refuses_bad_names(run, name):
    assert run("add_user", user=name) == refused("bad_value")


def test_user_name_of_12_characters_without_blanks(run):
    run("create", title="a")
    assert run("add_user", user=" abcdefghijkl ") == {"ok": True}
    assert run("assign", item=1, user="abcdefghijkl") == {"ok": True}


@pytest.mark.usefixtures("item_and_user")
def test_assign_and_unassign_in_the_journal(run):
    assert assignee(run) is None
    assert run("assign", item=1, user=" ann ") == {"ok": True}
    assert assignee(run) == "ann"
    assert run("assign", item=1, user=None) == {"ok": True}
    assert assignee(run) is None
    assert run("journal", item=1)["entries"] == [
        {"field": "assignee", "from": "ann", "to": None, "by": None},
        {"field": "assignee", "from": None, "to": "ann", "by": None},
    ]


@pytest.mark.usefixtures("item_and_user")
def test_assign_in_done_state(run):
    run("close", item=1)
    assert run("assign", item=1, user="ann") == {"ok": True}


@pytest.mark.usefixtures("item_and_user")
@pytest.mark.parametrize("name", ["bob", "Ann", "", "a" * 13])
def test_assign_refuses_unknown_user_and_changes_nothing(run, name):
    run("assign", item=1, user="ann")
    assert run("assign", item=1, user=name) == refused("unknown_user")
    assert assignee(run) == "ann"
    assert len(run("journal", item=1)["entries"]) == 1


@pytest.mark.parametrize("user", ["bob", None])
def test_unknown_item_comes_before_unknown_user(run, user):
    assert run("assign", item=9, user=user) == refused("unknown_item")
