import pytest

from directives import Align, Rule, read_directive, rule_lines
from errors import TextError


@pytest.mark.parametrize("line", [".rule", ".rule   ", ".rule \t "])
def test_rule_is_read(line):
    assert read_directive(line, 1) == Rule()


@pytest.mark.parametrize("line", [
    "", ".", "..", "...rule", ". rule", ".5", "._a", ".-", " .rule",
    "\t.rule", "rule.", "a .rule",
])
def test_other_lines_are_ordinary_text(line):
    assert read_directive(line, 1) is None


@pytest.mark.parametrize("line, message", [
    (".foo", "line 3: unknown directive: .foo"),
    (".foo  bar", "line 3: unknown directive: .foo"),
    (".Rule", "line 3: unknown directive: .Rule"),
    (".rules", "line 3: unknown directive: .rules"),
    (".rule-", "line 3: unknown directive: .rule-"),
    (".été\tx", "line 3: unknown directive: .été"),
    (".rule x", "line 3: bad argument: .rule"),
    (".rule\t -  - ", "line 3: bad argument: .rule"),
])
def test_wrong_directive_is_an_error(line, message):
    with pytest.raises(TextError) as raised:
        read_directive(line, 3)
    assert str(raised.value) == message


def test_rule_is_a_full_line():
    assert rule_lines(25) == ["-" * 25]


@pytest.mark.parametrize("alignment", ["left", "right", "center", "justify"])
def test_align_is_read(alignment):
    assert read_directive(f".align \t{alignment}  ", 1) == Align(alignment)


@pytest.mark.parametrize("argument", [
    "", "middle", "Left", "centre", "left right", "left.",
])
def test_align_needs_a_known_alignment(argument):
    with pytest.raises(TextError) as raised:
        read_directive(f".align {argument}", 3)
    assert str(raised.value) == "line 3: bad argument: .align"
