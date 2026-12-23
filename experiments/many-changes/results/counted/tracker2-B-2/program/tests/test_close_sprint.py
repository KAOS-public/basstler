"""Closing sprints and what a closed sprint still answers."""

import pytest

from test_limits import OK
from test_items import entry, refused, send  # noqa: F401
from test_sprints import FULL, field, may, sprint  # noqa: F401

UNKNOWN = refused("unknown_sprint")


@pytest.fixture
def june(may):
    """As `may`, with item 2 done in may too and sprint june (capacity 6)."""
    may("set_estimate", item=2, hours=4)
    may("plan", item=2, sprint="may")
    may("close", item=2)
    may("add_sprint", sprint="june", capacity=6)
    return may


def close(send, into="june", **fields):
    return send("close_sprint", sprint="may", into=into, **fields)


@pytest.mark.parametrize("into, target", [(" june ", "june"), (None, None)])
def test_unfinished_items_move_and_done_ones_stay(june, into, target):
    assert close(june, into) == OK
    assert field(june, "sprint", 1) == target
    assert field(june, "sprint", 2) == "may"
    assert june("journal", item=1)["entries"][0] == entry(
        "sprint", "may", target)
    assert sprint(june) == ([2], 0, 100)


def test_archived_items_keep_it(june):
    june("archive", item=2)
    assert close(june) == OK
    assert field(june, "sprint", 2) == "may"


@pytest.mark.parametrize("name, into", [
    ("may", "may"), ("may", " may "), ("no", "no")])
def test_same_sprint_twice(june, name, into):
    assert june("close_sprint", sprint=name, into=into, by="bo") == refused(
        "bad_value")


def test_order_of_errors(june):
    assert close(june, "no", by="bo") == refused("unknown_user")
    assert close(june, "no") == UNKNOWN
    assert june("close_sprint", sprint="no", into=None) == UNKNOWN
    assert field(june, "sprint", 1) == "may"


def test_closed_sprint_is_unknown_but_keeps_its_name(june):
    close(june)
    assert close(june, None) == UNKNOWN
    assert june("close_sprint", sprint="june", into="may") == UNKNOWN
    assert june("plan", item=2, sprint="may") == UNKNOWN
    change = {"do": "plan", "sprint": "may"}
    assert june("bulk", items=[1], change=change) == {**UNKNOWN, "item": 1}
    assert june("add_sprint", sprint="may", capacity=1) == refused("exists")
    assert june("sprint", sprint="may")["ok"]


def test_too_full_target_changes_nothing(june):
    june("set_estimate", item=1, hours=7)
    before = june("journal", item=1)
    assert close(june) == FULL
    assert field(june, "sprint", 1) == "may"
    assert june("journal", item=1) == before
    assert june("plan", item=1, sprint="may") == OK


def test_capacity_still_holds_for_reopened_items(june):
    june("set_estimate", item=2, hours=99)
    close(june)
    assert june("reopen", item=2) == FULL


def test_protection(june):
    june("add_user", user="ann")
    june("protect", on=True)
    assert close(june) == refused("not_allowed")
    assert close(june, by="ann") == OK
    assert june("journal", item=1)["entries"][0]["by"] == "ann"


def test_not_in_bulk(june):
    change = {"do": "close_sprint", "sprint": "may", "into": None}
    assert june("bulk", items=[1], change=change) == refused("bad_value")
