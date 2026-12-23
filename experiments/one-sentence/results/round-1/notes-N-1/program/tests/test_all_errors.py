"""`check` reports every wrong line, all other commands only the first."""

import io
import sys

import pytest

import main


def run(monkeypatch, capsys, arguments, text):
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(text.encode())))
    exit_code = main.main(arguments)
    return exit_code, capsys.readouterr().out.splitlines()


def assert_reports(monkeypatch, capsys, text, messages):
    """`check` reports all messages, any other command the first."""
    expected = [f"line {message}" for message in messages]
    assert run(monkeypatch, capsys, ["check"], text) == (1, expected)
    assert run(monkeypatch, capsys, ["titles"], text) == (1, expected[:1])


@pytest.mark.parametrize(
    "text, messages",
    [
        ("# A\n- a: x\n\n> Stir.\nfoo", ["2: bad amount", "5: unknown line"]),
        # One message for a line with several faults.
        ("-\n- : x\nserves: x", ["1: missing text", "2: no recipe yet",
                                 "3: no recipe yet"]),
        # A wrong title line starts a recipe, also as the first one.
        ("#\nserves: 1\n- salt\n>", ["1: missing text", "4: missing text"]),
        ("# A\n- salt\n#\nserves: 1\n- egg", ["3: missing text"]),
        ("# A\n- salt\n# a\nserves: 1\nserves: 2",
         ["3: duplicate title", "5: given twice"]),
        ("#\n#\n# A\n# A\n# a", ["1: missing text", "2: missing text",
                                "4: duplicate title", "5: duplicate title"]),
        # A wrong ingredient or step ends the information lines.
        ("# A\n-\nserves: 1", ["2: missing text", "3: too late"]),
        ("# A\n>\nserves: 1", ["2: missing text", "3: too late"]),
        ("# A\n- : 1\nserves: x", ["2: missing name", "3: too late"]),
        ("# A\n- a: 0\ntime: 1 h", ["2: bad amount", "3: too late"]),
        # But not one of an earlier recipe, or before the first title.
        ("- salt\n# A\nserves: 1", ["1: no recipe yet"]),
        ("serves: 1\n# A\nserves: 1", ["1: no recipe yet"]),
        # A key with a bad value has been given.
        ("# A\nserves: x\nserves: 2\nserves: y",
         ["2: bad value", "3: given twice", "4: given twice"]),
        ("# A\ntags:\n# B\ntags: a", ["2: bad value"]),
    ],
)
def test_check_reports_every_wrong_line(monkeypatch, capsys, text, messages):
    assert_reports(monkeypatch, capsys, text, messages)


@pytest.mark.parametrize(
    "command",
    [["show"], ["scale", "2"], ["names"], ["buy"], ["time"], ["json"],
     ["tags"], ["tagged", "a"]],
)
def test_other_commands_report_the_first(monkeypatch, capsys, command):
    result = run(monkeypatch, capsys, command, "foo\nbar")
    assert result == (1, ["line 1: unknown line"])


def test_check_of_one_recipe_reports_all_lines(monkeypatch, capsys):
    arguments = ["check", "--only", "missing"]
    result = run(monkeypatch, capsys, arguments, "foo\n# A\nbar")
    assert result == (1, ["line 1: unknown line", "line 3: unknown line"])


def test_wrong_call_goes_before_wrong_lines(monkeypatch, capsys):
    result = run(monkeypatch, capsys, ["check", "x"], "foo\nbar")
    assert result == (2, ["usage: too many arguments"])
