import pytest

from test_boxes import box, narrow
from test_render import rendered

LONGEST = "a" * 20


def test_value_stands_for_the_name():
    text = ".set product Super \t Tool\nThe {product}."
    assert rendered(text) == "The Super Tool.\n"


def test_only_lines_after_it_and_names_can_be_set_again():
    text = ".set a 1\n{a}\n.set a 2{a}\n{a}{a}"
    assert rendered(text) == "1\n\n2121\n"


def test_capital_and_small_letters_are_the_same():
    text = ".set Product x\n{product} {PRODUCT}\n.set PRODUCT y\n{Product}"
    assert rendered(text) == "x x\n\ny\n"


@pytest.mark.parametrize("line, printed", [
    ("{{a}", "{a}"),
    ("{{a}}", "{a}}"),
    ("{{{a}", "{v"),
    ("{{{{a}", "{{a}"),
    ("{{{{{a}}", "{{v}"),
    ("{{nope} {{", "{nope} {"),
    ("{{ } {{2nd} }}", "{ } {2nd} }}"),
    ("{a{a}}", "{av}"),
    ("{a}}{", "v}{"),
    ("{} { a } {1a} {a_} {-a}", "{} { a } {1a} {a_} {-a}"),
])
def test_braces(line, printed):
    assert rendered(f".set a v\n{line}") == printed + "\n"


@pytest.mark.parametrize("name", ["a", "a-1-", LONGEST])
def test_good_name(name):
    assert rendered(f".set {name} v\n{{{name}}}") == "v\n"


def test_value_put_in_is_not_searched_again():
    text = ".set a {{b}\n.set b x\n{a}"
    assert rendered(text) == "{b}\n"


@pytest.mark.parametrize("value, line, printed", [
    ("# Title", "{v}", "Title\n=====\n"),
    ("#", "{v} Title", "Title\n=====\n"),
    ("- a", "  {v}", "  - a\n"),
    (".rule", "{v}", "-" * 60 + "\n"),
    ("rule", ".{v}", "-" * 60 + "\n"),
])
def test_line_is_read_with_the_value(value, line, printed):
    assert rendered(f".set v {value}\n{line}") == printed


def test_directives_can_be_made_of_values():
    text = ".set s .set\n.set n b\n{s} {n} c\n{b}"
    assert rendered(text) == "c\n"


def test_values_in_list_items_and_titles():
    text = ".set a x y\n- {a}\n{a}\n.box {a}\n.end"
    assert narrow(text).stdout == "- x y x y\n\n" + box(title="x y")


def test_verbatim_text_stays_as_written():
    text = ".set e .end\n.set a v\n.verbatim\n{a}\n{e}\n.end\n{a}"
    assert rendered(text) == "{a}\n{e}\n\nv\n"


def test_verbatim_block_started_by_a_value():
    text = ".set v .verbatim\n.set a x\n{v}\n{a}\n.end\n{a}"
    assert rendered(text) == "{a}\n\nx\n"


def test_block_takes_values_over_and_undoes_changes():
    text = (".set a out\n.box\n{a}\n.set a in\n.set b new\n{a}\n.end\n"
            "{a}")
    assert narrow(text).stdout == box("out", "", "in") + "\nout\n"


@pytest.mark.parametrize("text, error", [
    (".set", "line 1: bad argument: .set"),
    (".set a", "line 1: bad argument: .set"),
    (".set 2nd \t", "line 1: bad argument: .set"),
    ("\n\n\n.set 2nd x", "line 4: bad name: 2nd"),
    (".set a_b x", "line 1: bad name: a_b"),
    (".set {{a} x", "line 1: bad name: {a}"),
    (f".set {LONGEST}B x", f"line 1: bad name: {LONGEST}B"),
    (".set n 2Nd\n.set {n} x", "line 2: bad name: 2Nd"),
    (".set n Foo\n.{n}", "line 2: unknown directive: .Foo"),
    (".set 2nd x\n.foo", "line 1: bad name: 2nd"),
    ("\n\n\n\n\n{prodct}", "line 6: unknown value: prodct"),
    ("{Nope}\n.set nope x", "line 1: unknown value: Nope"),
    (".set a v\n{a} {b} {c}", "line 2: unknown value: b"),
    (".foo {x}", "line 1: unknown value: x"),
    (".{x}", "line 1: unknown value: x"),
    (".rule {x}", "line 1: unknown value: x"),
    (".set 2nd {x}", "line 1: unknown value: x"),
    (".set a {a}", "line 1: unknown value: a"),
    ("# {x}", "line 1: unknown value: x"),
    ("- {x}", "line 1: unknown value: x"),
    (".table\n{x}\n.end", "line 2: unknown value: x"),
    (".table\n.end {x}\n.end", "line 2: unknown value: x"),
    (".box\n{x}", "line 2: unknown value: x"),
    (".box\n.set a v\n.end\n{a}", "line 4: unknown value: a"),
    (".end\n{x}", "line 1: nothing to end"),
    ("a\n.foo\n{x}", "line 2: unknown directive: .foo"),
    ("[^n]\n{x}", "line 2: unknown value: x"),
    (".box\n.box\n.box\n    - a\n{x}", "line 4: too narrow"),
    (".box\n.box\n.box\n    - a\nb\n{x}", "line 4: too narrow"),
])
def test_error(text, error):
    result = narrow(text)
    assert result.returncode == 1
    assert result.stdout == error + "\n"
