import pytest

from directives import HeadingNumbering, read_directive
from headings import Heading, HeadingNumbers
from helpers import error_of
from render import render


def titles_of(text):
    """Return the titles that a table of contents lists, without indents."""
    listed = render(f".toc\n.rule\n{text}").split("\n\n" + "-" * 60)[0]
    return [line.strip() for line in listed.splitlines()]


@pytest.mark.parametrize("argument, on", [("on", True), ("off", False)])
def test_numbering_is_read(argument, on):
    line = f".numbering \t{argument}  "
    assert read_directive(line, 1) == HeadingNumbering(on)


@pytest.mark.parametrize("argument", [
    "", "On", "OFF", "yes", "on off", "on.", "1",
])
def test_wrong_argument_is_an_error(argument):
    message = "line 2: bad argument: .numbering"
    assert error_of(f"\n.numbering {argument}") == message


def test_titles_are_numbered_as_in_the_requirement():
    text = ".numbering on\n### Tea\n# Food\n### Bread"
    assert titles_of(text) == ["0.0.1 Tea", "1 Food", "1.0.1 Bread"]


def test_numbering_is_off_at_the_start():
    assert titles_of("# A") == ["A"]
    assert HeadingNumbers().number(Heading(2, "A")) == Heading(2, "A")


def test_deeper_counts_start_again():
    text = ".numbering on\n## A\n## B\n### C\n# D\n## E\n### F\n## G\n### H"
    assert titles_of(text) == [
        "0.1 A", "0.2 B", "0.2.1 C", "1 D", "1.1 E", "1.1.1 F", "1.2 G",
        "1.2.1 H",
    ]


def test_headings_without_number_change_no_count():
    text = (".numbering on\n# A\n## B\n.numbering off\n# C\n## D\n"
            ".numbering on\n## E\n# F")
    assert titles_of(text) == ["1 A", "1.1 B", "C", "D", "1.2 E", "2 F"]


def test_blocks_do_not_end_numbering_or_counts():
    text = (".box\n.numbering on\n# A\n.end\n# B\n.quote\n# C\n"
            ".numbering off\n.end\n# D\n.columns 2\n.numbering on\n# E\n"
            ".next\n# F\n.end")
    assert titles_of(text) == ["1 A", "2 B", "3 C", "D", "4 E", "5 F"]


def test_number_is_part_of_the_printed_title():
    text = ".numbering on\n# Food\n## Bread\n### Rye"
    assert render(text) == (
        "1 Food\n======\n\n1.1 Bread\n---------\n\n1.1.1 Rye\n"
    )


def test_numbered_title_is_shortened_as_a_whole():
    text = ".numbering on\n# " + "a" * 19
    title = "1 " + "a" * 15 + "..."
    assert render(text, width=20) == f"{title}\n{'=' * 20}\n"


def test_toc_before_the_numbering_shows_numbers():
    assert render(".toc\n.numbering on\n## A").startswith("  0.1 A\n\n")


def test_numbering_prints_nothing_but_ends_paragraphs_and_lists():
    assert render(".numbering on\n.numbering off") == ""
    assert render("+ x\n.numbering on\n+ y") == "1. x\n\n1. y\n"


def test_verbatim_text_and_tables_change_nothing():
    text = (".numbering on\n.verbatim\n# A\n.numbering off\n.end\n"
            ".table\n# B\n.end\n# C")
    assert render(text).endswith("\n\n1 C\n===\n")


def test_numbering_can_come_from_a_value():
    assert titles_of(".set v on\n.numbering {v}\n# A") == ["1 A"]
