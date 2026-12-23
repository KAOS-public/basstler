import pytest

from helpers import error_of, printed


@pytest.mark.parametrize("line, shown", [
    ("{{tea}", "{tea}"),
    ("{{{tea}", "{green"),
    ("{{{{tea}", "{{tea}"),
    ("{{tea}}", "{tea}}"),
    ("{tea}}", "green}"),
    ("{{", "{"),
    ("{{{", "{{"),
    ("}}", "}}"),
    ("{ } {2nd} {{2nd}", "{ } {2nd} {2nd}"),
])
def test_a_doubled_brace_gives_one(line, shown):
    assert printed(f".set tea green\n{line}") == [shown]


def test_braces_are_halved_in_table_rows_but_not_in_verbatim_text():
    assert printed(".table\n{{a}\n.end") == ["{a}", "---"]
    assert printed(".verbatim\n{{a} {b}\n.end") == ["{{a} {b}"]


@pytest.mark.parametrize("text, message", [
    ("\n\n\n\n\n{prodct}", "line 6: unknown value: prodct"),
    ("{Prodct}", "line 1: unknown value: Prodct"),
    ("a {b} {c}", "line 1: unknown value: b"),
    (".foo {x}", "line 1: unknown value: x"),
    (".{x}", "line 1: unknown value: x"),
    (".rule {x}", "line 1: unknown value: x"),
    (".set 2nd {x}", "line 1: unknown value: x"),
    (".set a {a}", "line 1: unknown value: a"),
    (".note n {x}", "line 1: unknown value: x"),
    ("# {x}", "line 1: unknown value: x"),
    (".box {x}\n.end", "line 1: unknown value: x"),
    (".table\n{x}\n.end", "line 2: unknown value: x"),
    (".table\n{x}", "line 2: unknown value: x"),
    (".box\n{x}", "line 2: unknown value: x"),
    ("[^n]\n{x}", "line 2: unknown value: x"),
    (".foo\n{x}", "line 1: unknown directive: .foo"),
    ("a\n.foo\n{x}", "line 2: unknown directive: .foo"),
    ("{x}\n.foo", "line 1: unknown value: x"),
])
def test_reports_the_first_error(text, message):
    assert error_of(text) == message


@pytest.mark.parametrize("below", ["{x}", "- {x}", "- b\n{x}", "\n{x}"])
def test_a_narrow_item_above_is_reported_first(below):
    text = f".box\n.box\n    - a\n{below}\n.end\n.end"
    assert error_of(text, width=20) == "line 3: too narrow"


def test_on_a_narrow_item_line_the_unknown_value_comes_first():
    text = ".box\n.box\n    - {x}\n.end\n.end"
    assert error_of(text, width=20) == "line 3: unknown value: x"
