import pytest

from errors import BadName
from helpers import error_of
from names import Values, check_name, is_name
from render import render


@pytest.mark.parametrize("word", [
    "a", "Z", "product", "a1", "a-b", "a-", "été", "a" * 20,
])
def test_names(word):
    assert is_name(word)
    check_name(word)


@pytest.mark.parametrize("word", [
    "", "2nd", "-a", "a_b", "a.b", "a b", "{a}", "a²", "a" * 21,
])
def test_other_words_are_no_names(word):
    assert not is_name(word)
    with pytest.raises(BadName):
        check_name(word)


@pytest.mark.parametrize("line, result", [
    ("{a}", "X"),
    ("{A}{a} {a}.", "XX X."),
    ("{{a}", "{a}"),
    ("{{{a}", "{X"),
    ("{{{{a}", "{{a}"),
    ("{{a}}", "{a}}"),
    ("{{b}", "{b}"),
    ("{{", "{"),
    ("{{{", "{{"),
    ("{{ } {{2nd}", "{ } {2nd}"),
    ("}} a}}", "}} a}}"),
    ("{a{a}}", "{aX}"),
    ("{a{{a}", "{a{a}"),
    ("{a}}{", "X}{"),
    ("{ a } {} {2} {2nd} {a_} a}", "{ a } {} {2} {2nd} {a_} a}"),
    ("{" + "b" * 21 + "}", "{" + "b" * 21 + "}"),
])
def test_values_are_put_in(line, result):
    values = Values()
    values.set("a", "X")
    assert values.put_in(line, 1) == result


def test_value_that_is_put_in_is_not_searched_again():
    values = Values()
    values.set("a", "{b}")
    values.set("b", "Y")
    values.set("c", "{{")
    assert values.put_in("{a} {{a} {c}", 1) == "{b} {a} {{"


def test_value_is_printed_as_in_the_requirement():
    assert render(".set product Super Tool\n{Product}") == "Super Tool\n"


def test_value_holds_only_after_its_line_and_can_be_set_again():
    text = ".set a one\n{a}\n.set A {a} two\n{a}"
    assert render(text) == "one\n\none two\n"
    assert error_of("{a}\n.set a one") == "line 1: unknown value: a"


def test_set_prints_nothing_but_ends_paragraphs_and_lists():
    assert render(".set a b") == ""
    assert render("+ x\n.set a b\n+ y") == "1. x\n\n1. y\n"


def test_value_set_in_a_box_holds_after_it():
    text = ".box\n.set a b\n.end\n{a}"
    assert render(text, width=12).endswith("+\n\nb\n")


@pytest.mark.parametrize("value, line, printed", [
    ("#", "{v} T", "T\n=\n"),
    ("-", "{v} x", "- x\n"),
    (".rule", "{v}", "-" * 20 + "\n"),
    ("right", ".align {v}\nx", " " * 19 + "x\n"),
    ("T", ".box {v}\n.end", "+- T " + "-" * 14 + "+\n" +
     "+" + "-" * 18 + "+\n"),
    (".verbatim", "{v}\n{v}\n.end", "{v}\n"),
])
def test_line_is_read_as_if_written_with_the_value(value, line, printed):
    assert render(f".set v {value}\n{line}", width=20) == printed


def test_nothing_is_put_into_verbatim_text():
    text = ".set a .end\n.verbatim\n{a}\n.end\n{a}"
    assert error_of(text) == "line 5: nothing to end"
    assert render(".set a b\n.verbatim\n{a}\n.end") == "{a}\n"


def test_name_and_value_can_come_from_values():
    text = ".set n key word\n.set {n}\n{key}"
    assert render(text) == "word\n"


@pytest.mark.parametrize("line", [".set", ".set a", ".set a \t", ".set 2nd"])
def test_set_needs_a_name_and_a_value(line):
    assert error_of(line) == "line 1: bad argument: .set"


@pytest.mark.parametrize("name", ["2nd", "a_b", "{2nd}", "A" * 21])
def test_bad_name_is_reported_as_written(name):
    assert error_of(f"\n\n\n.set {name} x") == f"line 4: bad name: {name}"


def test_error_shows_the_name_after_values_are_put_in():
    assert error_of(".set a 2Nd\n.set {a} x") == "line 2: bad name: 2Nd"
    assert error_of(".set a foo\n.{a}") == "line 2: unknown directive: .foo"


def test_unknown_value_is_reported_as_in_the_requirement():
    text = "\n" * 5 + "Buy {prodct} now"
    assert error_of(text) == "line 6: unknown value: prodct"


def test_leftmost_unknown_value_is_reported_as_written():
    text = ".set a x\n{a} {{no} {Two} {three}"
    assert error_of(text) == "line 2: unknown value: Two"


@pytest.mark.parametrize("line", [
    "# {x}",
    "- {x}",
    ".foo {x}",
    ".{x}",
    ".rule {x}",
    ".set 2nd {x}",
    ".set a {x}",
    ".note a {x}",
    ".box {x}",
    ".quote {x}",
    ".end {x}",
    ".next {x}",
    ".verbatim {x}",
    ".table {x}",
    "[^none] {x}",
])
def test_unknown_value_comes_before_other_errors_of_its_line(line):
    assert error_of(line) == "line 1: unknown value: x"


@pytest.mark.parametrize("text", [
    ".table\na | {x}\n.end",
    ".table\n.end {x}",
    ".box\n{x}\n.end",
    ".quote\n{x}",
    ".columns 2\n{x}",
])
def test_unknown_value_is_reported_inside_blocks(text):
    assert error_of(text) == "line 2: unknown value: x"


def test_earlier_error_is_reported_before_an_unknown_value():
    assert error_of(".foo\n{x}") == "line 1: unknown directive: .foo"


def test_doubled_brace_in_table_and_not_in_verbatim_text():
    assert render(".table\n{{a}\n.end") == "{a}\n---\n"
    assert render(".verbatim\n{{a} {b}\n.end") == "{{a} {b}\n"
