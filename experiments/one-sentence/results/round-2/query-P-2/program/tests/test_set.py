"""Tests of the values given on the command line."""

import os
import subprocess
import sys

import pytest

from test_let import failed, printed, table
from test_main import MAIN

PEOPLE = table("name, age, city", "Ann, 31, Oslo", "Bo, 25, Rome")


def run(arguments, text):
    done = subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=text.encode(errors="surrogateescape"),
        capture_output=True,
    )
    assert done.stderr == b""
    return done.stdout.decode(errors="surrogateescape"), done.returncode


def settings(*pairs):
    return [argument for pair in pairs for argument in ("--set", pair)]


def shown(value, calculation="$v"):
    query = f"from t | let x = {calculation} | select x\n"
    out, code = run(settings(f"v={value}"), table("a", "1") + query)
    assert code == 0, out
    return out.removeprefix("x\n").removesuffix("\n\n")


def test_example():
    query = "from t | where age > $limit and city = $town | select name\n"
    result = run(settings("limit=30", "town=Oslo"), PEOPLE + query)
    assert result == printed("name", "Ann")


@pytest.mark.parametrize(
    "value, printed_as",
    [
        ("30", "30"),
        ("007", "7"),
        ("-1.50", "-1.5"),
        ("", ""),
        (" 7", '" 7"'),
        ("7 ", '"7 "'),
        ("1.", "1."),
        ("+1", "+1"),
        ("a=b=c", "a=b=c"),
        ("=", "="),
        ('"x"', '"""x"""'),
        ("$v", "$v"),
        ("--set", "--set"),
        ("Žofie", "Žofie"),
    ],
)
def test_values(value, printed_as):
    assert shown(value) == printed_as


@pytest.mark.parametrize(
    "value, calculation, result",
    [
        ("007", "$v + 1", "8"),
        ("007", 'length($v) & "|"', "1|"),
        ("2", "3 -$v", "1"),
        ("2", "3-$v", "1"),
        ("ab", "upper($v) & $v", "ABab"),
        ("", "length($v)", ""),
        ("5", "($v) * ($V)", "25"),
    ],
)
def test_calculations_with_values(value, calculation, result):
    assert shown(value, calculation) == result


def test_bytes_are_kept_in_any_locale():
    value = os.fsdecode(b"\xff\xc3\xa9")
    assert shown(value) == b"\xff\xc3\xa9".decode(errors="surrogateescape")
    assert shown(value, "length($v)") == "2"


@pytest.mark.parametrize(
    "condition_with_values",
    [
        "$n = 31 and age = $n",
        "($n) = age",
        "($n = age)",
        "not $n != age",
        "$text != 31 and age = 31",
        "$empty is missing and age = $n",
    ],
)
def test_conditions(condition_with_values):
    arguments = settings("n=31", "text=a", "empty=")
    query = f"from t | where {condition_with_values} | select name\n"
    assert run(arguments, PEOPLE + query) == printed("name", "Ann")


def test_a_later_value_counts_and_letter_case_means_nothing():
    arguments = settings("Town=Oslo", "tOWN=Rome")
    query = "from t | where city = $TOWN | select name\n"
    assert run(arguments, PEOPLE + query) == printed("name", "Bo")


@pytest.mark.parametrize("name", ["from", "table", "end", "select", "a_1", "not"])
def test_any_word_can_name_a_value(name):
    query = f"from t | where name = ${name} | select name\n"
    result = run(settings(f"{name}=Bo"), PEOPLE + query)
    assert result == printed("name", "Bo")


@pytest.mark.parametrize(
    "stages, message",
    [
        ("where age > $Limit", "unknown value Limit"),
        ("let x = $a & $b", "unknown value a"),
        ("let x = y & $b", "unknown column y"),
        ("let x = $b & y", "unknown value b"),
        ("where age = 1 and name = $a or y = 1", "unknown value a"),
        ("let age = $a", "unknown value a"),
        ("select y | where $a = 1", "unknown column y"),
        ("where $a = 1 | select y", "unknown value a"),
        ("where age > 99 | where age = $a", "unknown value a"),
        ("where $a = 1 |", "bad query"),
    ],
)
@pytest.mark.parametrize("data", [PEOPLE, table("name, age, city")])
def test_unset_values(stages, message, data):
    assert run([], data + f"from t | {stages}\n") == failed(message, data)


@pytest.mark.parametrize(
    "misused",
    [
        "where age > $ n",
        "where age > $",
        "where age > $1",
        "where age > $_n",
        "where age > $$n",
        "where age > -$n",
        "where age $n",
        "select $n",
        "sort $n",
        "first $n",
        "let $n = 1",
        "save $n",
    ],
)
def test_bad_query(misused):
    result = run(settings("n=1"), PEOPLE + f"from t | {misused}\n")
    assert result == failed("bad query", PEOPLE)


def test_a_dollar_in_quotes_or_cells_is_ordinary():
    text = table("a", "$v") + 'from t | where a = "$v"\n'
    assert run(settings("v=1"), text) == printed("a", "$v")


@pytest.mark.parametrize(
    "arguments",
    [
        ["x"],
        ["--set"],
        ["a=1"],
        ["--set", "a"],
        ["--set", ""],
        ["--set", "=1"],
        ["--set", "1a=1"],
        ["--set", "_a=1"],
        ["--set", "a =1"],
        ["--set", " a=1"],
        ["--set", "a\n=1"],
        ["--set", "é=1"],
        ["--set", "$a=1"],
        ["--set=a=1"],
        ["--SET", "a=1"],
        ["--set", "a=1", "--set"],
        ["--set", "a=1", "b=2"],
        ["--set", "--set", "a=1"],
        ["--help"],
        [""],
    ],
)
def test_bad_arguments(arguments):
    result = run(arguments, PEOPLE + "from t\nfrom nobody\n")
    assert result == ("error: bad arguments\n", 2)
