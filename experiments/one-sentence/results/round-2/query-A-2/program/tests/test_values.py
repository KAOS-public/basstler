"""Values given at the start with `--set` and used as `$<name>`."""

import pytest

from test_main import PEOPLE, run


def settings(*pairs):
    return [argument for pair in pairs for argument in ("--set", pair)]


def check(query, pairs, *printed):
    expected = "".join(f"{line}\n" for line in printed)
    out = run(PEOPLE + query + "\n", *settings(*pairs))
    assert out == (expected + "\n", 0)


def check_error(query, message, *pairs):
    out = run(PEOPLE + query + "\n", *settings(*pairs))
    assert out == (f"error line 6: {message}\n\n", 1)


def test_example():
    query = "from people | where age > $limit and name = $who"
    check(query, ["limit=30", "who=Ann"], "name,age", "Ann,31")


@pytest.mark.parametrize(
    "value, printed",
    [
        ("Oslo", "Oslo"),
        ("007", "7"),
        ("-2.50", "-2.5"),
        ("a=b=c", "a=b=c"),
        ("=", "="),
        (" 7", '" 7"'),
        ("7 ", '"7 "'),
        ('"7"', '"""7"""'),
        ("a, b", '"a, b"'),
        ("+7", "+7"),
        (".5", ".5"),
        ("1e3", "1e3"),
        ("7\n", "7\n"),
        ("$v", "$v"),
        ("", ""),
    ],
)
def test_values_as_printed(value, printed):
    query = "from people | first 1 | let w = $v | select w"
    check(query, [f"v={value}"], "w", printed)


@pytest.mark.parametrize(
    "value, result", [("5", "36"), ("-5", "26"), ("0.5", "31.5")]
)
def test_numbers_calculate(value, result):
    query = "from people | first 1 | let w = age+$v | select w"
    check(query, [f"v={value}"], "w", result)


def test_minus_right_behind_a_value_subtracts():
    query = "from people | first 1 | let w = $v -1 | select w"
    check(query, ["v=5"], "w", "4")


def test_other_texts_are_not_numbers():
    query = "from people | let w = $v + 1"
    check_error(query, "not a number:  7", "v= 7")


def test_empty_value_is_missing():
    check("from people | where $v is missing", ["v="], "name,age", "Ann,31", "Bo,25")
    check("from people | where name != $v", ["v="], "name,age")


@pytest.mark.parametrize(
    "condition",
    [
        "$v = name",
        "(($v)) = name",
        "upper($v) = upper(name)",
        '$v & name = "BoBo"',
        "not $v != name",
    ],
)
def test_places_of_a_value(condition):
    check(f"from people | where {condition}", ["v=Bo"], "name,age", "Bo,25")


def test_later_value_counts_and_letters_of_names_do_not():
    query = "from people | where name = $WHO"
    check(query, ["who=Ann", "Who=Bo"], "name,age", "Bo,25")


@pytest.mark.parametrize("name", ["from", "select", "is", "a_1"])
def test_names_may_be_words(name):
    query = f"from people | where name = ${name}"
    check(query, [f"{name}=Bo"], "name,age", "Bo,25")


def test_dollar_inside_a_text_is_kept():
    query = 'from people | first 1 | let w = "$v" | select w'
    check(query, ["v=1"], "w", "$v")


@pytest.mark.parametrize(
    "query, message",
    [
        ("from people | where age > $Nope", "unknown value Nope"),
        ("from people | where age > 99 | let w = $x", "unknown value x"),
        ("from people | where age = 1 and $x = $y", "unknown value x"),
        ("from people | where nope = $x", "unknown column nope"),
        ("from people | where $x = nope", "unknown value x"),
        ("from people | let w = name + 1 + $x", "unknown value x"),
        ("from nobody | where $x = 1", "unknown table nobody"),
        ("from people | where $x = 1 | sort", "bad query"),
    ],
)
def test_unknown_names(query, message):
    check_error(query, message)


@pytest.mark.parametrize(
    "query",
    [
        "from people | where age > $",
        "from people | where age > $ v",
        "from people | where age > $1",
        "from people | where age > $_v",
        "from people | where age > $$v",
        "from $v",
        "from people | select $v",
        "from people | sort $v",
        "from people | first $v",
        "from people | let $v = 1",
        "from people | save $v",
    ],
)
def test_bad_places(query):
    check_error(query, "bad query", "v=1")


@pytest.mark.parametrize(
    "arguments",
    [
        ["--set"],
        ["a=1"],
        ["--set", "a"],
        ["--set", "=1"],
        ["--set", "1a=1"],
        ["--set", "_a=1"],
        ["--set", "a =1"],
        ["--set", "a-b=1"],
        ["--set", "$a=1"],
        ["--set=a=1"],
        ["--SET", "a=1"],
        ["--help"],
        ["--set", "a=1", "b=2"],
        ["--set", "a=1", "--set"],
        [""],
    ],
)
def test_bad_arguments(arguments):
    assert run(PEOPLE + "from people\n", *arguments) == (
        "error: bad arguments\n",
        2,
    )
