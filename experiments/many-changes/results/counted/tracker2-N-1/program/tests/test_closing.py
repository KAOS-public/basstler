import pytest

from conftest import OK, refused


@pytest.fixture
def two_sprints(run):
    """Items 1 (done), 2 (doing) and 3 (open), 2 hours each, are in may."""
    run("add_sprint", sprint="may", capacity=10)
    run("add_sprint", sprint="june", capacity=4)
    for number in (1, 2, 3):
        run("create", title="Paint")
        run("set_estimate", item=number, hours=2)
        run("plan", item=number, sprint="may")
    run("close", item=1)
    run("start", item=2)
    return run


def sprints_of(run):
    return [run("show", item=number)["sprint"] for number in (1, 2, 3)]


def numbers_in(run, name):
    return [item["item"] for item in run("sprint", sprint=name)["items"]]


@pytest.mark.parametrize("into, expected", [(" june ", "june"), (None, None)])
def test_unfinished_items_move(two_sprints, into, expected):
    answer = two_sprints("close_sprint", sprint=" may ", into=into)
    assert answer == OK
    assert sprints_of(two_sprints) == ["may", expected, expected]
    assert two_sprints("journal", item=2)["entries"][0] == {
        "field": "sprint", "from": "may", "to": expected, "by": None,
    }


def test_archived_items_keep_the_sprint(two_sprints):
    two_sprints("archive", item=1)
    assert two_sprints("close_sprint", sprint="may", into="june") == OK
    assert two_sprints("show", item=1)["sprint"] == "may"


@pytest.mark.parametrize("name, into", [
    ("may", "may"), ("may", " may "), ("july", "july"),
])
def test_same_sprint_twice(two_sprints, name, into):
    answer = two_sprints("close_sprint", sprint=name, into=into)
    assert answer == refused("bad_value")


@pytest.mark.parametrize("name, into", [("july", None), ("may", "july")])
def test_unknown_sprint_changes_nothing(two_sprints, name, into):
    answer = two_sprints("close_sprint", sprint=name, into=into)
    assert answer == refused("unknown_sprint")
    assert sprints_of(two_sprints) == ["may"] * 3


def test_full_target_leaves_the_sprint_open(two_sprints):
    two_sprints("set_estimate", item=3, hours=3)
    answer = two_sprints("close_sprint", sprint="may", into="june")
    assert answer == refused("sprint_full")
    assert sprints_of(two_sprints) == ["may"] * 3
    assert two_sprints("plan", item=1, sprint="may") == OK


def test_closed_sprint_still_answers_and_keeps_its_name(two_sprints):
    two_sprints("close_sprint", sprint="may", into=None)
    assert numbers_in(two_sprints, " may ") == [1]
    answer = two_sprints("add_sprint", sprint="may", capacity=1)
    assert answer == refused("exists")


@pytest.mark.parametrize("do, fields", [
    ("plan", {"item": 1, "sprint": "may"}),
    ("close_sprint", {"sprint": "may", "into": None}),
    ("close_sprint", {"sprint": "june", "into": "may"}),
])
def test_closed_sprint_is_unknown_to_others(two_sprints, do, fields):
    two_sprints("close_sprint", sprint="may", into=None)
    assert two_sprints(do, **fields) == refused("unknown_sprint")


def test_reopened_item_stays_within_capacity(two_sprints):
    two_sprints("close_sprint", sprint="may", into=None)
    two_sprints("set_estimate", item=1, hours=11)
    assert two_sprints("reopen", item=1) == refused("sprint_full")
    two_sprints("set_estimate", item=1, hours=10)
    assert two_sprints("reopen", item=1) == OK
    assert numbers_in(two_sprints, "may") == [1]


def test_protection(two_sprints):
    two_sprints("protect", on=True)
    answer = two_sprints("close_sprint", sprint="may", into=None)
    assert answer == refused("not_allowed")
