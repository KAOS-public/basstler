import subprocess
import sys
from pathlib import Path

import pytest

from club.cli import run
from helpers import CLUB, out


def test_print():
    assert out("print") == [
        'member anna "Anna, Berg"', 'member bob "bob Lind"',
        'member zoe "Zoe Adler"', 'group band "Brass Band"',
        'group choir "The Choir"', "join anna band 2023", "join anna choir",
        "join zoe choir 2022 2024", "leader zoe choir", "fee band 2023 0.25",
        "fee choir 2020 30.00", "fee choir 2025 0.00", "discount anna 50",
        "paid anna 2024 5.00", "paid zoe 2024 100.00",
    ]


def test_names_order_members_ignoring_ascii_case_then_ids():
    text = 'member c "ab"\nmember b "Ab"\nmember a "Abc"\nmember d "_"'
    ids = [line.split()[1] for line in out("print", text)]
    assert ids == ["d", "b", "c", "a"]


def test_roster_and_groups_and_show():
    assert out("roster choir") == ["zoe | Zoe Adler | leader",
                                   "anna | Anna, Berg"]
    assert out("groups") == ["band | Brass Band | 1", "choir | The Choir | 2"]
    assert out("show anna") == [
        "member | anna | Anna, Berg", "discount | 50",
        "group | band | Brass Band", "group | choir | The Choir",
        "paid | 2024 | 5.00",
    ]


def test_bill_keeps_fees_discounts_and_rounds_once():
    # (30.00 + 0.25) / 2 = 15.125
    assert out("bill 2024") == [
        "anna | Anna, Berg | 15.13", "zoe | Zoe Adler | 30.00",
        "total | 45.13",
    ]
    assert out("bill 2025") == ["anna | Anna, Berg | 0.13", "total | 0.13"]
    assert out("bill 2019") == ["none"]


def test_due_and_years():
    assert out("due 2024") == ["anna | Anna, Berg | 10.13", "total | 10.13"]
    assert out("years") == [
        "2020 | 15.00 | 0.00 | 15.00", "2023 | 45.13 | 0.00 | 45.13",
        "2024 | 45.13 | 105.00 | 10.13", "2025 | 0.13 | 0.00 | 0.13",
    ]


def test_group_option_and_csv():
    assert out("--group band --csv bill 2024") == [
        'anna,"Anna, Berg",15.13', "total,15.13"]


@pytest.mark.parametrize("command, message", [
    ("roster Choir!", "unknown group Choir!"),
    ("show choir", "unknown member choir"),
    ("bill 24 --group x", "bad year 24"),
    ("due 2024 --group x", "unknown group x"),
])
def test_refusals(command, message):
    assert out(command, code=1) == [message]


def test_nothing_to_print():
    for command in ("print", "groups", "years", "bill 2024 --csv"):
        assert out(command, "") == ["none"]


def test_force():
    text = 'member anna Anna\nmember bob "Bob Lind"'
    assert out("print --force", text, code=1) == [
        "line 1: bad statement", 'member bob "Bob Lind"']
    assert out("roster x --force", text, code=1) == [
        "line 1: bad statement", "unknown group x"]
    assert out("print", text, code=1) == ["line 1: bad statement"]
    assert out("print --force") == out("print")


@pytest.mark.parametrize("command", [
    "", "fly", "check x", "roster", "roster a b", "bill", "check --csv",
    "check --force", "print --csv", "groups --group a", "bill 2024 --group",
    "bill 2024 --group --csv", "groups --csv --csv", "groups --csv=x",
    "groups --", "groups --x",
])
def test_usage(command):
    def unread():
        raise AssertionError("the file must not matter")

    assert run(command.split(), unread) == (["usage: main.py <command>"], 2)


def test_program_reads_utf8_from_standard_input():
    main = Path(__file__).parent.parent / "main.py"
    text = CLUB + 'member eva "Éva"\n'
    result = subprocess.run(
        [sys.executable, main, "show", "eva"], input=text.encode(),
        capture_output=True, env={"LC_ALL": "C"})
    assert result.returncode == 0
    assert result.stdout.decode() == "member | eva | Éva\n"
