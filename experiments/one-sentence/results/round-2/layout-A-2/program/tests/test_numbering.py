import pytest

from layout import render
from test_boxes import assert_error, boxed


def test_example():
    text = ".numbering on\n### Tea\n# Food\n### Bread"
    assert render(text) == [
        "0.0.1 Tea", "", "1 Food", "======", "", "1.0.1 Bread"]


def test_each_level_counts_and_resets_the_deeper_ones():
    text = (".toc\n.numbering on\n# a\n## b\n### c\n### d\n## e\n### f\n"
            "# g\n## h")
    printed = render(text)
    assert printed[:printed.index("")] == [
        "1 a", "  1.1 b", "    1.1.1 c", "    1.1.2 d", "  1.2 e",
        "    1.2.1 f", "2 g", "  2.1 h"]


def test_off_at_the_start_and_after_off_without_counting():
    text = ("### a\n.numbering on\n### b\n.numbering off\n# c\n### d\n"
            ".numbering on\n.numbering on\n### e")
    assert render(text) == [
        "a", "", "0.0.1 b", "", "c", "=", "", "d", "", "0.0.2 e"]


def test_switch_and_counts_run_through_blocks():
    text = ".box\n.numbering on\n### a\n.end\n### b\n.box\n### c\n.end"
    assert render(text, 20) == [
        *boxed("0.0.1 a"), "", "0.0.2 b", "", *boxed("0.0.3 c")]


def test_number_is_shortened_and_underlined_with_the_title():
    assert render(".numbering on\n# " + "x" * 20, 20) == [
        "1 " + "x" * 15 + "...", "=" * 20]


def test_number_is_listed_by_an_earlier_toc():
    assert render(".toc\n.numbering on\n## a") == [
        "  0.1 a", "", "0.1 a", "-----"]


def test_switch_prints_nothing():
    assert render(".numbering on\n.numbering off") == []


@pytest.mark.parametrize("line", [
    ".numbering", ".numbering yes", ".numbering On", ".numbering on off",
])
def test_bad_argument(line):
    assert_error(line, "line 1: bad argument: .numbering")
