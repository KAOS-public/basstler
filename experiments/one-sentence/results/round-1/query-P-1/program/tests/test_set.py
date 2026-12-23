import pytest
from test_main import PEOPLE, run


def settings(*pairs):
    return [word for pair in pairs for word in ("--set", pair)]


def shown(value, calculation="$v"):
    """Returns the output line of a calculation with `v` set to `value`."""
    query = f"table t\na\n1\nend\nfrom t | let x = {calculation} | select x\n"
    out, code = run(query, settings(f"v={value}"))
    assert code == 0, out
    return out.removeprefix("x\n").removesuffix("\n\n")


def test_example():
    table = "table p\nname, age, city\nAnn, 31, Oslo\nBo, 45, Rome\n"
    query = "end\nfrom p | where age > $limit and city = $town\n"
    out = run(table + query, settings("limit=30", "town=Oslo"))
    assert out == ("name,age,city\nAnn,31,Oslo\n\n", 0)


@pytest.mark.parametrize(
    "value, expected",
    [
        ("007", "7"),
        ("-1.50", "-1.5"),
        ("1.", "1."),
        ("+1", "+1"),
        (" 1", '" 1"'),
        ('"1"', '"""1"""'),
        ("a=b", "a=b"),
        ("=", "="),
        (" x, y ", '" x, y "'),
        ("$v", "$v"),
        ("é", "é"),
        ("", ""),
    ],
)
def test_value_as_given(value, expected):
    assert shown(value) == expected


@pytest.mark.parametrize(
    "value, calculation, expected",
    [
        ("2", "$v * 3", "6"),
        ("2", "$v-1", "1"),
        ("2", "$v -1", "1"),
        ("2", "($v) & $V", "22"),
        ("é", "length($v)", "1"),
        ("", "$v & 1", ""),
        ("9" * 5000, "$v + 1", "1" + "0" * 5000),
    ],
)
def test_value_in_calculations(value, calculation, expected):
    assert shown(value, calculation) == expected


def test_value_is_read_as_utf8_in_any_locale():
    env = {"LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
    query = "table t\na\né\nend\nfrom t | where a = $v\n"
    assert run(query, settings("v=é"), env) == ("a\né\n\n", 0)


@pytest.mark.parametrize(
    "condition",
    ["$e is missing", "not $e = $e", "($n) < age", "not $n > age"],
)
def test_value_in_conditions(condition):
    query = f"from people | where {condition} | where name = $who\n"
    out = run(PEOPLE + query, settings("e=", "n=20", "who=Bo"))
    assert out == ("name,age\nBo,25\n\n", 0)


def test_later_value_counts_and_capitals_make_no_difference():
    query = "from people | where name = $WHO | select name\n"
    out = run(PEOPLE + query, settings("who=Ann", "Who=Bo"))
    assert out == ("name\nBo\n\n", 0)


def test_words_of_the_language_can_be_set():
    query = "from people | where age = $from + $select | select name\n"
    out = run(PEOPLE + query, settings("from=20", "select=5"))
    assert out == ("name\nBo\n\n", 0)


@pytest.mark.parametrize(
    "line, message",
    [
        ("from people | where age = $Nope", "unknown value Nope"),
        ("from people | let x = $a + y", "unknown value a"),
        ("from people | let x = y + $a", "unknown column y"),
        ("from people | where $a = 1 or $b = 1", "unknown value a"),
        ("from people | where 1 = 1 or $b = 1", "unknown value b"),
        ("from people | let age = $a", "unknown value a"),
        ("from people | select x | where age = $a", "unknown column x"),
        ("from people | where age = $a | select x", "unknown value a"),
        ("from nobody | where age = $a", "unknown table nobody"),
        ("from people | where name + 1 = 1 | let x = $a",
         "not a number: Ann"),
    ],
)
def test_unknown_value(line, message):
    out = run(PEOPLE + line + "\n")
    assert out == (f"error line 6: {message}\n\n", 1)


def test_unknown_value_is_found_without_rows():
    out = run("table t\na\nend\nfrom t | where a = $x\n")
    assert out == ("error line 4: unknown value x\n\n", 1)


@pytest.mark.parametrize(
    "line",
    [
        "from $v",
        "from people | select $v",
        "from people | sort $v",
        "from people | first $v",
        "from people | save $v",
        "from people | let $v = 1",
        "from people | where age = $ v",
        "from people | where age = $",
        "from people | where age = $1",
        "from people | where age = $_v",
        "from people | where age = $$v",
        "from people | where age = $v$v",
        "from people | where age = $nope |",
    ],
)
def test_bad_query(line):
    out = run(PEOPLE + line + "\n", settings("v=1"))
    assert out == ("error line 6: bad query\n\n", 1)


@pytest.mark.parametrize(
    "arguments",
    [
        ["--set"],
        ["a=1"],
        ["a=1", "--set"],
        ["--set", "a"],
        ["--set", ""],
        ["--set", "=1"],
        ["--set", "1a=1"],
        ["--set", "_a=1"],
        ["--set", "a b=1"],
        ["--set", "a =1"],
        ["--set", "$a=1"],
        ["--set", "é=1"],
        ["--set=a=1"],
        ["--Set", "a=1"],
        ["--help"],
        ["--set", "a=1", "b=2"],
        ["--set", "a=1", "--set"],
        [""],
    ],
)
def test_bad_arguments(arguments):
    out = run(PEOPLE + "from people\n", arguments)
    assert out == ("error: bad arguments\n", 2)
