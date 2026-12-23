import pytest

from test_boxes import EDGE, assert_error, narrow, row
from test_render import render


def test_example():
    text = ".set product Super Tool\nBuy {product} now."
    assert render(text) == "Buy Super Tool now.\n"


@pytest.mark.parametrize(
    "line, printed",
    [
        ("{a}{a}", "XX"),
        ("{{a}", "{a}"),
        ("{{a}}", "{a}}"),
        ("{{{a}", "{X"),
        ("{{{{a}", "{{a}"),
        ("{a}{{a}{a}", "X{a}X"),
        ("{{", "{"),
        ("{{ } {{2nd}", "{ } {2nd}"),
        ("} }} a}", "} }} a}"),
        ("{ {a} }", "{ X }"),
        ("{x{a}}", "{xX}"),
        ("{ a } {} { } {2nd} {a_} {a", "{ a } {} { } {2nd} {a_} {a"),
    ],
)
def test_what_is_replaced(line, printed):
    assert render(f".set a X\n{line}") == f"{printed}\n"


def test_value_holds_only_in_later_lines():
    text = ".set a 1\n{a}\n.set a 2\n{a}"
    assert render(text) == "1\n\n2\n"
    assert_error("{a}\n.set a 1", "line 1: unknown value: a")


@pytest.mark.parametrize("name", ["a", "A1-b-", "n" * 20])
def test_names(name):
    text = f".set {name} v\n{{{name.swapcase()}}}"
    assert render(text) == "v\n"


def test_longer_braced_word_stays():
    word = "{" + "n" * 21 + "}"
    assert render(word) == f"{word}\n"


def test_value_put_in_is_not_searched_again():
    text = ".set a {{b}\n.set b X\n{a}"
    assert render(text) == "{b}\n"


def test_value_is_built_from_earlier_values():
    text = ".set a X\n.set b {a} {{b}\n.set a Y\n{b}"
    assert render(text) == "X {b}\n"


@pytest.mark.parametrize(
    "value, line, printed",
    [
        ("#", "{v} Title", "Title\n=====\n"),
        ("-", "{v} item", "- item\n"),
        (".rule", "{v}", "-" * 60 + "\n"),
        ("right", ".align {v}\nx", " " * 59 + "x\n"),
        (".verbatim", "{v}\n{v}\n.end", "{v}\n"),
    ],
)
def test_line_is_read_as_if_written_with_the_value(value, line, printed):
    assert render(f".set v {value}\n{line}") == printed


def test_verbatim_text_is_left_alone():
    text = ".set a .end\n.verbatim\n{a}\n.set a 2\n.end\nx{a}"
    assert render(text) == "{a}\n.set a 2\n\nx.end\n"


def test_box_title_and_item():
    text = ".set t Hi\n.box {t}\n- {t}\n.end"
    assert narrow(text) == ["+- Hi -------------+", row("- Hi"), EDGE]


def test_value_set_in_a_box_lasts_after_it():
    assert render(".box\n.set a X\n.end\n{a}").endswith("\nX\n")


def test_set_prints_nothing_and_ends_a_paragraph():
    assert render(".set a X") == ""
    assert render("one\n.set a X\ntwo") == "one\n\ntwo\n"


@pytest.mark.parametrize(
    "line", [".set", ".set  \t ", ".set a", ".set a  ", ".set 2nd", ".set {{a} "]
)
def test_missing_name_or_value(line):
    assert_error(line, "line 1: bad argument: .set")


@pytest.mark.parametrize(
    "name", ["2nd", "-a", "a_b", "a.b", "{}", "n" * 21]
)
def test_bad_name(name):
    assert_error(f"\n\n\n.set {name} v", f"line 4: bad name: {name}")


def test_errors_show_the_name_after_values_are_put_in():
    assert_error(".set a 2nd\n.set {a} v", "line 2: bad name: 2nd")
    assert_error(".set a foo\n.{a}", "line 2: unknown directive: .foo")


def test_unknown_value_example():
    text = ".set product Tea\n\n\n\n\nBuy {prodct} now."
    assert_error(text, "line 6: unknown value: prodct")


def test_leftmost_unknown_value_is_reported_as_written():
    text = ".set a X\n{a} {{no} {Two} {three}"
    assert_error(text, "line 2: unknown value: Two")


@pytest.mark.parametrize(
    "line",
    [
        "# {x}",
        "- {x}",
        "+ {x}",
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
        "[^gone] {x}",
    ],
)
def test_unknown_value_comes_before_other_errors(line):
    assert_error(line, "line 1: unknown value: x")


def test_unknown_value_comes_before_too_narrow():
    text = ".box\n" * 3 + "- {x}"
    assert_error(text, "line 4: unknown value: x")


@pytest.mark.parametrize("line", ["a|{x}", ".end {x}"])
def test_unknown_value_in_a_table(line):
    assert_error(f".table\n{line}\n.end", "line 2: unknown value: x")


def test_doubled_brace_in_table_and_set_value():
    assert render(".table\n{{a}\n.end") == "{a}\n---\n"
    assert render(".set v {{w}\n{v}") == "{w}\n"


def test_verbatim_keeps_doubled_and_unknown_braces():
    assert render(".verbatim\n{{x} {y}\n.end") == "{{x} {y}\n"
