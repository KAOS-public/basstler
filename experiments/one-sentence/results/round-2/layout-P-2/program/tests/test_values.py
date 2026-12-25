import pytest

from render import render
from test_boxes import boxed
from test_directives import assert_text_error
from test_render import run


def test_example():
    result = run(["render"], ".set product Super Tool\nBuy {product}.\n")
    assert (result.returncode, result.stdout) == (0, b"Buy Super Tool.\n")


def test_value_holds_only_in_lines_after_and_can_be_set_again():
    text = ".set a 1\n{a}\n.set a 2\n{a}"
    assert render(text) == "1\n\n2\n"
    assert_text_error("{a}\n.set a 1", "line 1: unknown value: a")


def test_set_prints_nothing_and_ends_paragraph():
    assert render(".set a 1") == ""
    assert render("x\n.set a 1\ny") == "x\n\ny\n"


def test_blanks_in_value_become_one_space():
    text = ".set\ta \t b \t c \r\n.verbatim\n.end\n[{a}]"
    assert render(text) == "[b c]\n"


@pytest.mark.parametrize("line, printed", [
    ("{a}{a} x{a}y", "11 x1y"),
    ("{{a}", "{a}"),
    ("{{a}}", "{a}}"),
    ("{{{a}", "{1"),
    ("{{{a}}}", "{1}}"),
    ("{{{{a}", "{{a}"),
    ("{{b}", "{b}"),
    ("{{", "{"),
    ("{{ } {{2nd} }}", "{ } {2nd} }}"),
    ("{b {a} c}", "{b 1 c}"),
    ("{a {a}", "{a 1"),
    ("{a}}", "1}"),
    ("{} { a } {a_} {1} {-a} {2nd}", "{} { a } {a_} {1} {-a} {2nd}"),
    ("{A}", "1"),
])
def test_braces(line, printed):
    assert render(f".set a 1\n{line}") == printed + "\n"


def test_value_put_in_is_not_searched_again():
    text = ".set b {{a}\n.set c {{{{\n.set a 1\n{b} {c}"
    assert render(text) == "{a} {{\n"


def test_inner_value_does_not_complete_outer_braces():
    assert render(".set a b\n.set b 2\n{x {a}}") == "{x b}\n"


def test_value_in_value_is_put_in_when_set():
    assert render(".set a 1\n.set b {a}\n.set a 2\n{b}") == "1\n"


@pytest.mark.parametrize("value, line, printed", [
    ("# T", "{v}", "T\n=\n"),
    ("- i", "{v}", "- i\n"),
    ("+ i", "  {v}", "  1. i\n"),
    (".rule", "{v}", "-" * 60 + "\n"),
    ("right", ".align {v}\nz", " " * 59 + "z\n"),
    (".verbatim", "{v}\n{v}\n.end", "{v}\n"),
])
def test_line_is_read_with_the_values(value, line, printed):
    assert render(f".set v {value}\n{line}") == printed


def test_name_of_directive_can_be_a_value():
    assert_text_error(
        ".set d .foo\n{d}", "line 2: unknown directive: .foo"
    )


def test_box_title():
    printed = boxed([], top="+- T --------------+")
    assert render(".set t T\n.box {t}\n.end", 20) == printed


def test_verbatim_text_is_kept():
    text = ".set a 1\n.set e .end\n.verbatim\n{a}\n{e}\n.end\n{a}"
    assert render(text) == "{a}\n{e}\n\n1\n"


def test_value_set_in_box_ends_with_the_box():
    text = ".set a 1\n.box\n{a}\n.set a 2\n.set b 3\n{a}\n.end\n{a}"
    assert render(text, 20) == boxed(["1", "", "2"]) + "\n1\n"
    assert_text_error(text + " {b}", "line 8: unknown value: b")


@pytest.mark.parametrize("name", [
    "a", "Z9", "a-", "a--b", "é", "x" * 20,
])
def test_good_names(name):
    assert render(f".set {name} v\n{{{name}}}") == "v\n"


def test_capital_and_small_letters_are_the_same():
    text = ".set Product v\n{product} {PRODUCT}\n.set PRODUCT w\n{Product}"
    assert render(text) == "v v\n\nw\n"


@pytest.mark.parametrize("name", [
    "2nd", "-a", "a_b", "a.b", "a²", "x" * 21,
])
def test_bad_names(name):
    assert_text_error(
        f"\n\n\n.set {name} v", f"line 4: bad name: {name}"
    )


def test_bad_name_in_braces():
    assert_text_error(".set {{a} v", "line 1: bad name: {a}")


@pytest.mark.parametrize("line", [
    "{prodct}", "x {prodct} {other}", ".foo {prodct}", ".rule {prodct}",
    ".set {prodct} v", ".set a {prodct}", ".set {prodct}",
    ".note n {prodct}", ".box {prodct}", ".quote {prodct}",
    ".columns {prodct}", ".end {prodct}", "# {prodct}", "- {prodct}",
    "[^no label] {prodct}", "{{{prodct}",
])
def test_unknown_value_comes_before_other_errors(line):
    assert_text_error(f"a\n{line}", "line 2: unknown value: prodct")


def test_unknown_value_is_named_as_written():
    assert_text_error("{ProDct}", "line 1: unknown value: ProDct")


@pytest.mark.parametrize("text", [
    ".table\n{a}", ".table\n.end {a}", ".box\n{a}", ".columns 2\n{a}",
])
def test_unknown_value_in_block(text):
    assert_text_error(text, "line 2: unknown value: a")


def test_unknown_value_ends_the_command_with_one_line():
    result = run(["render"], "ok\n{prodct}\n")
    assert (result.returncode, result.stdout) == (
        1, b"line 2: unknown value: prodct\n"
    )


def test_name_that_is_too_long_stays_in_braces():
    line = "{" + "x" * 21 + "}"
    assert render(line) == line + "\n"


def test_bad_name_is_shown_with_values_put_in():
    assert_text_error(".set a 2Nd\n.set {a} v", "line 2: bad name: 2Nd")


@pytest.mark.parametrize("line", [
    ".set", ".set  ", ".set a", ".set a \t\r", ".set 2nd",
])
def test_name_or_value_missing(line):
    assert_text_error(line, "line 1: bad argument: .set")
