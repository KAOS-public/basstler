import subprocess
import sys

import pytest

from test_main import MAIN, PEOPLE


def run(arguments, *queries, table=PEOPLE):
    result = subprocess.run(
        [sys.executable, str(MAIN), *arguments],
        input=table + "".join(query + "\n" for query in queries),
        capture_output=True,
        text=True,
    )
    assert result.stderr == ""
    return result.stdout, result.returncode


def settings(*pairs):
    return [argument for pair in pairs for argument in ("--set", pair)]


def shown(value, query="from people | first 1 | let x = $v | select x"):
    out, code = run(settings(f"v={value}"), query)
    assert code == 0
    return out


def error(message):
    return f"error line 6: {message}\n\n", 1


def test_values_in_a_condition():
    arguments = settings("limit=30", "who=Ann")
    query = "from people | where age > $limit and name = $who"
    assert run(arguments, query) == ("name,age\nAnn,31\n\n", 0)


@pytest.mark.parametrize(
    "value, out",
    [
        ("007", "7"),
        ("-2.50", "-2.5"),
        ("a=b", "a=b"),
        (" x ", '" x "'),
        ('"12"', '"""12"""'),
        ("1e3", "1e3"),
        (" 5", '" 5"'),
        ("", ""),
    ],
)
def test_how_a_value_is_read(value, out):
    assert shown(value) == f"x\n{out}\n\n"


def test_number_value_computes_and_text_value_does_not():
    query = "from people | first 1 | let x = age-$v"
    assert run(settings("v=-1"), query) == ("name,age,x\nAnn,31,32\n\n", 0)
    assert run(settings("v= 1"), query) == error("not a number:  1")


def test_empty_value_is_missing():
    query = "from people | where $v is missing | select name"
    assert run(settings("v="), query) == ("name\nAnn\nBo\n\n", 0)


def test_in_functions_and_parentheses():
    query = "from people | first 1 | where (upper($v) & name) = $w | select name"
    assert run(settings("v=a", "w=AAnn"), query) == ("name\nAnn\n\n", 0)


def test_later_value_counts_and_case_does_not():
    query = "from people | first 1 | let x = $VALUE | select x"
    assert run(settings("value=1", "Value=2"), query) == ("x\n2\n\n", 0)


def test_words_of_the_language_are_names():
    query = "from people | first 1 | let x = $from + $count | select x"
    assert run(settings("from=1", "count=2"), query) == ("x\n3\n\n", 0)


def test_dollar_inside_quotes_is_text():
    assert shown("1", 'from people | first 1 | let x = "$v" | select x') == "x\n$v\n\n"


@pytest.mark.parametrize(
    "query, message",
    [
        ("from people | where age > $Nope", "unknown value Nope"),
        ("from people | first 0 | let x = $a", "unknown value a"),
        ("from people | where nope = $a", "unknown column nope"),
        ("from people | where $a = nope", "unknown value a"),
        ("from people | let x = name + 1 | let y = $a", "not a number: Ann"),
        ("from people | where 1 = 1 or $a = 1", "unknown value a"),
        ("from people | let name = $a", "unknown value a"),
        ("from people | where $a = 1 |", "bad query"),
    ],
)
def test_order_of_errors(query, message):
    assert run([], query) == error(message)


@pytest.mark.parametrize(
    "stage",
    [
        "where age > $ v",
        "where age > $",
        "where age > $1",
        "where age > $_v",
        "where age > $vé",
        "where age > -$v",
        "select $v",
        "first $v",
        "sort $v",
        "let $v = 1",
        "group name: sum($v) as s",
        "save $v",
    ],
)
def test_bad_query(stage):
    assert run(settings("v=1"), f"from people | {stage}") == error("bad query")


@pytest.mark.parametrize(
    "arguments",
    [
        ["--set"],
        ["x=1"],
        ["--set=x=1"],
        ["--sat", "x=1"],
        ["--set", "x"],
        ["--set", "=1"],
        ["--set", "1x=1"],
        ["--set", "x y=1"],
        ["--set", "x =1"],
        ["--set", "$x=1"],
        ["--set", "x=1", "extra"],
        ["--set", "x=1", "--set"],
        [""],
    ],
)
def test_bad_arguments(arguments):
    assert run(arguments, "from people") == ("error: bad arguments\n", 2)
