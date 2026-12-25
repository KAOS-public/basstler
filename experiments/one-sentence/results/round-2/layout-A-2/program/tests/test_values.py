import pytest

from layout import render
from test_boxes import assert_error


def test_example():
    text = ".set product Super Tool\nUse {product} now."
    assert render(text) == ["Use Super Tool now."]


def test_value_has_single_blanks_and_none_at_its_ends():
    text = ".set  a \t x \t  y  \n.verbatim\n.end\n[{a}]"
    assert render(text) == ["[x y]"]


def test_only_lines_after_the_setting_get_the_value():
    assert render(".set a 1\n{a}\n.set a 2\n{a}") == ["1", "", "2"]
    assert_error("{a}\n.set a 1", "line 1: unknown value: a")


def test_directive_lines_that_follow_each_other():
    text = ".set a x\n.set b {a}y\n.set a z\n.set c {b}{a}\n{c}"
    assert render(text) == ["xyz"]


@pytest.mark.parametrize("line, printed", [
    ("{a}{A}", "VV"),
    ("{{a}", "{a}"),
    ("{{{a}", "{V"),
    ("{{{{a}", "{{a}"),
    ("{{a}}", "{a}}"),
    ("{{none}", "{none}"),
    ("{{ {{", "{ {"),
    ("{x{{a}", "{x{a}"),
    ("{ {a}", "{ V"),
    ("{a}}{", "V}{"),
    ("}}", None),
    ("{} { } { a } {a b} {2nd} {-a} {a_b} {a", None),
    ("{" + "x" * 21 + "}", None),
])
def test_braces(line, printed):
    assert render(f".set a V\n{line}") == [printed or line]


def test_value_put_in_is_not_searched_again():
    text = ".set b B\n.set open {\n.set a {open}b}\n{a} {open}b}"
    assert render(text) == ["{b} {b}"]


def test_name_made_by_braces_is_not_searched_again():
    assert render(".set in a\n.set a no\n{{{in}}") == ["{a}"]


@pytest.mark.parametrize("value, printed", [
    ("# T", ["T", "="]),
    ("- x", ["- x"]),
    ("+ x", ["1. x"]),
    (".rule", ["-" * 60]),
])
def test_line_is_read_as_if_written_with_the_value(value, printed):
    assert render(f".set v {value}\n{{v}}") == printed


def test_values_in_directives_titles_and_headings():
    text = (".set d set\n.{d} side right\n.set t Top\n.align {side}\n"
            ".box {t}\n# {t}\n{t}\n.end")
    assert render(text, 12) == [
        "+- Top ----+",
        "| Top      |",
        "| ===      |",
        "|          |",
        "|      Top |",
        "+----------+",
    ]


def test_values_are_not_put_into_verbatim_text():
    text = (".set a V\n.set e .end\n.set v .verbatim\n{v}\n{a}\n{e}\n"
            ".set a W\n.end\n{a}")
    assert render(text) == ["{a}", "{e}", ".set a W", "", "V"]


def test_verbatim_text_keeps_unknown_names_and_doubled_braces():
    assert render(".verbatim\n{none} {{a}\n.end") == ["{none} {{a}"]


def test_value_set_in_a_block_stays_after_it():
    assert render(".box\n.set a V\n.end\n{a}")[-1] == "V"


@pytest.mark.parametrize("name", ["a", "Ab-9-", "x" * 20, "\u00e9t\u00e9"])
def test_names(name):
    assert render(f".set {name} V\n{{{name.upper()}}}") == ["V"]


@pytest.mark.parametrize("name", [
    "2nd", "-a", "a_b", "a.b", "x" * 21, "a\u00b2",
])
def test_bad_name(name):
    assert_error(f"a\n\n\n.set {name} v", f"line 4: bad name: {name}")


def test_bad_name_with_braces():
    assert_error(".set {{a} v", "line 1: bad name: {a}")


def test_bad_name_is_shown_with_values_put_in():
    assert_error(".set a 2Nd\n.set {A} v", "line 2: bad name: 2Nd")


@pytest.mark.parametrize("line", [".set", ".set  ", ".set a", ".set 2nd"])
def test_name_or_value_missing(line):
    assert_error(line, "line 1: bad argument: .set")


def test_first_error_comes_first():
    assert_error(".set 2 x\n.foo", "line 1: bad name: 2")
    assert_error(".foo\n.set 2 x", "line 1: unknown directive: .foo")


@pytest.mark.parametrize("text, message", [
    (".set product x\nUse {prodct}.", "line 2: unknown value: prodct"),
    ("{{a} {Two} {one}", "line 1: unknown value: Two"),
    (".foo {x}", "line 1: unknown value: x"),
    (".set 2nd {x}", "line 1: unknown value: x"),
    (".end {x}", "line 1: unknown value: x"),
    ("# {x}", "line 1: unknown value: x"),
    ("- {x}", "line 1: unknown value: x"),
    (".box {x}", "line 1: unknown value: x"),
    (".note a {x}", "line 1: unknown value: x"),
    (".table\na|{x}\n.end", "line 2: unknown value: x"),
    (".box\n{x}", "line 2: unknown value: x"),
    ("[^none]\n{x}", "line 2: unknown value: x"),
    (".foo\n{x}", "line 1: unknown directive: .foo"),
])
def test_unknown_value(text, message):
    assert_error(text, message)


@pytest.mark.parametrize("after", ["{x}", ".rule {x}", "# {x}"])
def test_error_of_an_earlier_line_comes_first(after):
    assert_error(f".box\n.box\n.box\n- a\n{after}", "line 4: too narrow")
