"""Values set on the command line and used as `$name`."""
import pytest

from test_main import PEOPLE, run

QUERY_LINE = len(PEOPLE.splitlines()) + 1


def set_arguments(*settings):
    return [part for setting in settings for part in ("--set", setting)]


def assert_answer(settings, query, *lines):
    expected = (0, "\n".join(lines) + "\n\n")
    assert run(PEOPLE + query + "\n", *set_arguments(*settings)) == expected


def assert_error(settings, query, message):
    expected = (1, f"error line {QUERY_LINE}: {message}\n\n")
    assert run(PEOPLE + query + "\n", *set_arguments(*settings)) == expected


def test_example():
    table = "table p\nname, age, city\nAnn, 31, Oslo\nBo, 25, Oslo\nCy, 40, Rome\nend\n"
    query = "from p | where age > $limit and city = $town | select name\n"
    arguments = set_arguments("limit=30", "town=Oslo")
    assert run(table + query, *arguments) == (0, "name\nAnn\n\n")


@pytest.mark.parametrize(
    "value, printed",
    [
        ("007", "7"),
        ("-1.50", "-1.5"),
        ("Oslo", "Oslo"),
        (" 5", '" 5"'),
        ("5 ", '"5 "'),
        ("+5", "+5"),
        ("1.", "1."),
        ('"a"', '"""a"""'),
        ("a=b", "a=b"),
        ("=", "="),
        ("a,b", '"a,b"'),
        ("$x", "$x"),
        ("", ""),
    ],
)
def test_what_a_value_is(value, printed):
    query = "from people | first 1 | let v = $x | select v"
    assert_answer([f"x={value}"], query, "v", printed)


def test_number_values_are_computed_with():
    query = "from people | first 1 | let v = $n -$n - $n&$n | select v"
    assert_answer(["n=2"], query, "v", "-22")


def test_text_value_is_not_a_number():
    assert_error(["n= 2"], "from people | let v = $n + 1", "not a number:  2")


def test_empty_value_is_missing():
    query = "from people | where $x is missing | select name"
    assert_answer(["x="], query, "name", "Ann", "Bo")


@pytest.mark.parametrize(
    "condition",
    [
        "not $n > age",
        "($n) < age",
        "upper($t) = upper(name) and age = $n + 1",
    ],
)
def test_values_in_conditions(condition):
    query = f"from people | where {condition} | select name"
    assert_answer(["n=30", "t=ann"], query, "name", "Ann")


def test_later_setting_counts_in_any_letters():
    query = "from people | where name = $WHO | select name"
    assert_answer(["who=Ann", "Who=Bo"], query, "name", "Bo")


def test_words_of_the_language_are_names():
    query = "from people | where age = $from and name = $select | select age"
    assert_answer(["from=25", "select=Bo"], query, "age", "25")


def test_dollar_in_quotes_is_text():
    query = 'from people | first 1 | let v = "$x" | select v'
    assert_answer(["x=1"], query, "v", "$x")


@pytest.mark.parametrize(
    "stages, message",
    [
        ("where age > $Limit", "unknown value Limit"),
        ("let v = $a + $b", "unknown value a"),
        ("where $v = x", "unknown value v"),
        ("where x = $v", "unknown column x"),
        ("select x | where age = $v", "unknown column x"),
        ("let age = $v", "unknown value v"),
        ("where age = $v | pick", "bad query"),
    ],
)
def test_unknown_value(stages, message):
    assert_error([], f"from people | {stages}", message)


def test_unknown_value_is_reported_without_rows():
    text = "table t\na\nend\nfrom t | where a = $v\n"
    assert run(text) == (1, "error line 4: unknown value v\n\n")


@pytest.mark.parametrize(
    "stage",
    [
        "where age = $",
        "where age = $ x",
        "where age = $1",
        "where age = $_x",
        "where age = $$x",
        "where age = -$x",
        "first $x",
        "select $x",
        "let $x = 1",
        "sort $x",
    ],
)
def test_dollar_out_of_place(stage):
    assert_error(["x=1"], f"from people | {stage}", "bad query")


@pytest.mark.parametrize(
    "arguments",
    [
        ["x=1"],
        ["--set"],
        ["--set", "x"],
        ["--set", "=1"],
        ["--set", "1x=1"],
        ["--set", "_x=1"],
        ["--set", "x =1"],
        ["--set", "$x=1"],
        ["--set=x=1"],
        ["--Set", "x=1"],
        ["--set", "x=1", "--set"],
        ["--set", "x=1", "y=2"],
        ["--help"],
        [""],
    ],
)
def test_bad_arguments(arguments):
    expected = (2, "error: bad arguments\n")
    assert run(PEOPLE + "from people\n", *arguments) == expected
