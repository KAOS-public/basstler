import pytest

from helpers import error_of, printed


def titles(text, width=40):
    """Return the titles listed by a table of contents before the text."""
    output = printed(f".toc\n{text}", width)
    return [line.strip() for line in output[:output.index("")]]


def test_numbers_each_level():
    assert printed(".numbering on\n# a\n## b\n### c") == [
        "1 a", "===", "", "1.1 b", "-----", "", "1.1.1 c"]


def test_levels_without_heading_show_zero():
    text = ".numbering on\n### Tea\n# Food\n### Bread"
    assert titles(text) == ["0.0.1 Tea", "1 Food", "1.0.1 Bread"]


def test_heading_sets_back_only_deeper_levels():
    text = ".numbering on\n# a\n## b\n### c\n## d\n### e\n# f\n## g"
    assert titles(text) == [
        "1 a", "1.1 b", "1.1.1 c", "1.2 d", "1.2.1 e", "2 f", "2.1 g"]


def test_off_at_the_start_and_after_off():
    text = "# a\n.numbering on\n# b\n.numbering off\n# c"
    assert titles(text) == ["a", "1 b", "c"]


def test_unnumbered_headings_change_no_count():
    text = (".numbering on\n# a\n## b\n.numbering off\n# c\n## d\n"
            ".numbering on\n## e")
    assert titles(text)[-1] == "1.2 e"


def test_on_again_does_not_set_back():
    text = ".numbering on\n# a\n.numbering on\n# b"
    assert titles(text) == ["1 a", "2 b"]


def test_counts_run_through_blocks_and_columns():
    text = (".numbering on\n# a\n.box\n# b\n.end\n.columns 2\n# c\n.next\n"
            ".quote\n# d\n.end\n.end\n# e")
    assert titles(text) == ["1 a", "2 b", "3 c", "4 d", "5 e"]


def test_switch_inside_a_block_ends_with_it():
    text = ".box\n.numbering on\n# a\n.end\n# b\n.numbering on\n# c"
    assert titles(text) == ["1 a", "b", "2 c"]


def test_switch_off_inside_a_block_ends_with_it():
    text = ".numbering on\n.box\n.numbering off\n# a\n.end\n# b"
    assert titles(text) == ["a", "1 b"]


def test_block_starts_with_the_switch_around_it():
    output = printed(".numbering on\n.box\n### a\n.end", 12)
    assert output[1] == "| 0.0.1 a  |"


def test_number_is_shortened_with_the_title():
    text = ".toc\n.numbering on\n# abcdefgh"
    assert printed(text, 20)[0] == "1 abcdefgh"
    assert printed(".numbering on\n# abcdefghijklmnopqrst", 20) == [
        "1 abcdefghijklmno...", "=" * 20]


@pytest.mark.parametrize("argument", ["", "ON", "yes", "on off"])
def test_bad_argument(argument):
    assert error_of(f".numbering {argument}") == (
        "line 1: bad argument: .numbering")
