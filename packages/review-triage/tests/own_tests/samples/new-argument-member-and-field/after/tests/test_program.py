from __future__ import annotations

import program
from program import State, Ticket, shown


def test_mark_is_shown():
    assert shown(Ticket(1), mark="!") == "!1"


def test_long_text():
    assert Ticket(1).text(long=True) == "1 "


def test_title_is_kept():
    assert Ticket(1, title="a").title == "a"


def test_state_is_late():
    assert program.State.LATE == "late"


def test_state_is_read():
    assert State("late").value == "late"


def test_title_is_empty():
    assert Ticket(1).title == ""
