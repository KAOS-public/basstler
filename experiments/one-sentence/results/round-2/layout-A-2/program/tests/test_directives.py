import subprocess
import sys
from pathlib import Path

import pytest

import directives
from layout import render

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def run(text, *options):
    result = subprocess.run(
        [sys.executable, str(MAIN), "render", *options],
        input=text.encode("utf-8", "surrogateescape"), capture_output=True,
        env={"PYTHONIOENCODING": "utf-8:surrogateescape"},
    )
    return result.returncode, result.stdout.decode(), result.stderr.decode()


@pytest.mark.parametrize("line", [".rule", ".rule  ", ".rule \t "])
def test_rule_is_a_full_line(line):
    assert render(line) == ["-" * 60]


def test_rule_has_the_width_of_the_option():
    assert run(".rule", "--width", "25") == (0, "-" * 25 + "\n", "")


def test_directives_end_paragraphs_and_are_separated_by_one_empty_line():
    line = "-" * 20
    assert render("a\n.rule\n.rule\nb\n\n\n.rule\n# T", 20) == [
        "a", "", line, "", line, "", "b", "", line, "", "T", "="]


@pytest.mark.parametrize("line", [
    ".", ". rule", "..rule", ".5", "._x", " .rule", "\t.rule", "a .rule",
])
def test_other_lines_with_a_dot_are_text(line):
    assert render(f"a\n{line}\nb") == [" ".join(["a", *line.split(), "b"])]


@pytest.mark.parametrize("line, name", [
    (".foo", ".foo"), (".Rule", ".Rule"), (".rules x", ".rules"),
    (".rule-", ".rule-"), (".\u00e9t\u00e9\t1", ".\u00e9t\u00e9"),
])
def test_unknown_directive(line, name):
    assert run(f"a\n\n{line}\n") == (
        1, f"line 3: unknown directive: {name}\n", "")


@pytest.mark.parametrize("line", [".rule x", ".rule\t-  ", ".rule .rule"])
def test_rule_takes_no_argument(line):
    assert run(line) == (1, "line 1: bad argument: .rule\n", "")


@pytest.mark.parametrize("text, message", [
    (".rule x\n.foo", "line 1: bad argument: .rule"),
    ("# T\ntext\n.foo\n.rule x", "line 3: unknown directive: .foo"),
])
def test_only_the_first_error_and_no_layout(text, message):
    assert run(text) == (1, message + "\n", "")


def test_unprintable_name_is_escaped():
    assert run(".a\udcff") == (1, "line 1: unknown directive: .a\\udcff\n", "")


def test_wrong_option_comes_before_errors_in_the_text():
    assert run(".foo", "--width", "1") == (
        2, "error: bad value: --width: 1\n", "")


def test_argument_has_single_blanks_and_none_at_its_ends(monkeypatch):
    monkeypatch.setitem(
        directives.DIRECTIVES, ".echo", lambda argument, width: [argument])
    assert render(".echo \t a  \t b  ") == ["a b"]


def test_part_that_prints_nothing_leaves_no_empty_line(monkeypatch):
    monkeypatch.setitem(
        directives.DIRECTIVES, ".none", lambda argument, width: [])
    assert render(".none\na\n.none\n.none\nb\n.none") == ["a", "", "b"]
