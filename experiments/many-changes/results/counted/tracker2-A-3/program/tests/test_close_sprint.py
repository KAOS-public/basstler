import pytest

from test_items import OK, entry, journal, refused, send  # noqa: F401
from test_sprints import everything, may, plan, show, sprint  # noqa: F401


def close(send, name="may", into="june"):
    return send("close_sprint", sprint=name, into=into)


@pytest.fixture
def planned(may):
    """Items 1 (done), 2 (doing) and 3 (open) in may; june has room for 5."""
    may("add_sprint", sprint="june", capacity=5)
    may("set_estimate", item=1, hours=5)
    for number in (1, 2, 3):
        plan(may, number)
    may("close", item=1)
    may("start", item=2)
    return may


def sprints_of_items(send):
    return [show(send, number)["sprint"] for number in (1, 2, 3)]


@pytest.mark.parametrize("into", ["june", " june ", None])
def test_unfinished_items_move_and_done_items_stay(planned, into):
    target = into and into.strip()
    assert close(planned, " may ", into) == OK
    assert sprints_of_items(planned) == ["may", target, target]
    assert journal(planned, 2)[0] == entry("sprint", "may", target)


def test_archived_items_keep_the_sprint(planned):
    planned("archive", item=1)
    assert close(planned) == OK
    assert show(planned, 1)["sprint"] == "may"


@pytest.mark.parametrize("name, into", [
    ("may", "may"), ("may", " may "), ("july", "july"), (" ", "june"),
    (None, "june"), ("may", " "), ("may", 1)])
def test_bad_values(planned, name, into):
    assert close(planned, name, into) == refused("bad_value")


@pytest.mark.parametrize("name, into", [
    ("july", "june"), ("july", None), ("may", "july")])
def test_unknown_sprints(planned, name, into):
    before = everything(planned)
    assert close(planned, name, into) == refused("unknown_sprint")
    assert everything(planned) == before


def test_closed_sprint_still_answers_and_keeps_its_name(planned):
    close(planned)
    answer = sprint(planned)
    assert [item["item"] for item in answer["items"]] == [1]
    assert (answer["hours"], answer["progress"]) == (0, 100)
    assert planned("add_sprint", sprint="may", capacity=1) == (
        refused("exists"))


@pytest.mark.parametrize("do, fields", [
    ("plan", {"item": 2, "sprint": "may"}),
    ("plan", {"item": 1, "sprint": "may"}),
    ("close_sprint", {"sprint": "may", "into": "june"}),
    ("close_sprint", {"sprint": "may", "into": None}),
    ("close_sprint", {"sprint": "june", "into": "may"}),
])
def test_closed_sprint_is_unknown_to_other_commands(planned, do, fields):
    close(planned)
    before = everything(planned)
    assert planned(do, **fields) == refused("unknown_sprint")
    assert everything(planned) == before


def test_bulk_cannot_plan_into_a_closed_sprint(planned):
    close(planned)
    answer = planned("bulk", items=[2], change={"do": "plan", "sprint": "may"})
    assert answer == {**refused("unknown_sprint"), "item": 2}


def test_full_target_refuses_and_changes_nothing(planned):
    planned("set_estimate", item=3, hours=2)  # 4 and 2 do not fit into 5
    before = everything(planned)
    assert close(planned) == refused("sprint_full")
    assert everything(planned) == before
    assert plan(planned, 3) == OK  # may is still open


def test_only_members_close_a_sprint_under_protection(planned):
    planned("add_user", user="ann")
    planned("protect", on=True)
    assert close(planned) == refused("not_allowed")
    assert planned("close_sprint", sprint="may", into=None, by="ann") == OK


def test_reopened_item_stays_in_its_closed_sprint(planned):
    close(planned)
    assert planned("reopen", item=1) == OK
    assert show(planned, 1)["sprint"] == "may"
    assert plan(planned, 1, None) == OK
