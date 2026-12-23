import pytest

from test_boxes import assert_error
from test_render import render


def titles(text, *options):
    """Return the lines of the list of all headings of the text."""
    return render(f".toc\n{text}", *options).split("\n\n")[0].splitlines()


def test_example():
    text = ".numbering on\n### Tea\n# Food\n### Bread"
    assert render(text) == (
        "0.0.1 Tea\n\n1 Food\n======\n\n1.0.1 Bread\n"
    )


def test_off_at_the_start():
    assert render("# a") == "a\n=\n"


def test_deeper_counts_start_again():
    text = ".numbering on\n# a\n## b\n### c\n## d\n### e\n# f\n### g\n## h"
    assert titles(text) == [
        "1 a",
        "  1.1 b",
        "    1.1.1 c",
        "  1.2 d",
        "    1.2.1 e",
        "2 f",
        "    2.0.1 g",
        "  2.1 h",
    ]


def test_headings_without_number_change_no_count():
    text = (
        "# a\n.numbering on\n# b\n## c\n.numbering off\n# d\n## e\n"
        ".numbering on\n## f"
    )
    assert titles(text) == ["a", "1 b", "  1.1 c", "d", "  e", "  1.2 f"]


def test_counts_run_on_through_blocks():
    text = (
        ".numbering on\n# a\n.box\n# b\n.end\n.columns 2\n# c\n.next\n# d\n"
        ".end\n# e"
    )
    assert titles(text) == ["1 a", "2 b", "3 c", "4 d", "5 e"]


@pytest.mark.parametrize(
    "inside, after, listed",
    [("on", "", ["1 a", "b"]), ("off", ".numbering on\n", ["a", "1 b"])],
)
def test_switch_ends_with_its_block(inside, after, listed):
    text = f"{after}.box\n.numbering {inside}\n# a\n.end\n# b"
    assert titles(text) == listed


def test_switch_is_inherited_by_a_block():
    assert titles(".numbering on\n.quote\n# a\n.end") == ["1 a"]


def test_number_counts_for_the_underline_and_the_width():
    printed = render(f".numbering on\n# {'a' * 19}", "--width", "20")
    assert printed == f"1 {'a' * 15}...\n{'=' * 20}\n"


def test_prints_nothing_and_ends_a_paragraph():
    assert render(".numbering on") == ""
    assert render("one\n.numbering off\ntwo") == "one\n\ntwo\n"


def test_argument_from_a_value():
    assert render(".set s on\n.numbering {s}\n### a") == "0.0.1 a\n"


@pytest.mark.parametrize("argument", ["", " On", " yes", " on off", " 1"])
def test_bad_argument(argument):
    assert_error(
        f".numbering{argument}", "line 1: bad argument: .numbering"
    )
