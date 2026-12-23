import pytest

from errors import TextError
from render import render


def test_value_stands_for_its_name():
    text = ".set product Super Tool\nThe {product}."
    assert render(text) == "The Super Tool.\n"


def test_blanks_in_a_value_are_those_of_an_argument():
    assert render(".set a  x \t y \n[{a}]") == "[x y]\n"


def test_set_prints_nothing_and_ends_a_paragraph():
    assert render("a\n.set x 1\nb") == "a\n\nb\n"


def test_name_can_be_set_again():
    text = ".set a 1\n{a}\n.set a 2\n{a}"
    assert render(text) == "1\n\n2\n"


def test_capital_and_small_letters_are_the_same():
    assert render(".set Product x\n{pRODUCT} {product}") == "x x\n"


@pytest.mark.parametrize("line", [
    "{}", "{ a }", "{2nd}", "{-a}", "{a_b}", "{" + "a" * 21 + "}",
])
def test_stays_as_written(line):
    assert render(line) == line + "\n"


def test_longest_name():
    name = "a1-" + "b" * 17
    assert render(f".set {name} x\n{{{name}}}") == "x\n"


def test_replaced_inside_further_braces_from_left_to_right():
    text = ".set a b\n.set b c\n{{a}} {a}{b} {{{a}}}"
    assert render(text) == "{a}} bc {b}}\n"


def test_a_value_put_in_is_not_searched_again():
    text = ".set a {{b}\n.set b no\n{a}"
    assert render(text) == "{b}\n"


def test_value_is_put_into_the_set_line():
    text = ".set a 1\n.set b {a}{a}\n.set a 2\n{b}"
    assert render(text) == "11\n"


def test_name_can_come_from_a_value():
    assert render(".set a b\n.set {a} c\n{b}") == "c\n"


@pytest.mark.parametrize("value, printed", [
    (".rule", "-" * 20),
    ("# T", "T\n="),
    ("- item", "- item"),
    ("+ item", "1. item"),
])
def test_line_is_read_as_if_written_with_the_value(value, printed):
    assert render(f".set x {value}\n{{x}}", 20) == printed + "\n"


def test_value_after_a_paragraph_can_start_a_directive():
    text = ".set x .rule\na\n{x}\nb"
    assert render(text, 20) == "a\n\n" + "-" * 20 + "\n\nb\n"


def test_value_in_a_directive():
    text = ".set d right\n.align {d}\nx"
    assert render(text, 20) == " " * 19 + "x\n"


def test_verbatim_text_is_left_alone():
    text = ".set a .end\n.verbatim\n{a}\n.end\nx{a}"
    assert render(text) == "{a}\n\nx.end\n"


def test_line_after_verbatim_is_replaced():
    text = ".set a 1\n.verbatim\n.end\n{a}"
    assert render(text) == "1\n"


def test_setting_inside_a_box_is_undone_at_its_end():
    text = ".set a out\n.box\n{a}\n.set a in\n{a}\n.end\n{a}"
    printed = render(text, 20)
    assert "| out " in printed
    assert "| in " in printed
    assert printed.endswith("\n\nout\n")


@pytest.mark.parametrize("text, message", [
    (".set", "line 1: bad argument: .set"),
    (".set a", "line 1: bad argument: .set"),
    (".set 2nd", "line 1: bad argument: .set"),
    ("\n\n\n.set 2nd x", "line 4: bad name: 2nd"),
    (".set {{a} x", "line 1: bad name: {a}"),
    (".set a 2Nd\n.set {a} x", "line 2: bad name: 2Nd"),
    (".set " + "a" * 21 + " x", "line 1: bad name: " + "a" * 21),
    (".set e .Foo\n{e}", "line 2: unknown directive: .Foo"),
])
def test_errors(text, message):
    with pytest.raises(TextError) as error:
        render(text)
    assert str(error.value) == message
