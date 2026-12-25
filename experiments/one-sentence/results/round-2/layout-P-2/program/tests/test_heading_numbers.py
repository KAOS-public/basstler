import pytest

from render import render
from test_boxes import boxed
from test_columns import columns
from test_directives import assert_text_error
from test_render import run

ON = ".numbering on\n"


def titles(text):
    """Return the lines of the contents of the text."""
    return render(f".toc\n{text}").split("\n\n")[0].split("\n")


def test_example():
    result = run(["render"], ".numbering on\n### Tea\n# Food\n### Bread\n")
    printed = b"0.0.1 Tea\n\n1 Food\n======\n\n1.0.1 Bread\n"
    assert (result.returncode, result.stdout) == (0, printed)


def test_counts_of_deeper_levels_start_again():
    text = ON + "# a\n## b\n### c\n### d\n## e\n### f\n# g\n## h\n### i"
    assert titles(text) == [
        "1 a", "  1.1 b", "    1.1.1 c", "    1.1.2 d", "  1.2 e",
        "    1.2.1 f", "2 g", "  2.1 h", "    2.1.1 i",
    ]


def test_level_without_heading_shows_zero():
    assert titles(ON + "## a\n# b") == ["  0.1 a", "1 b"]


def test_off_at_the_start_and_prints_nothing():
    assert render("# a") == "a\n=\n"
    assert render(".numbering on\n.numbering off") == ""
    assert render("x\n.numbering on\ny") == "x\n\ny\n"


def test_off_stops_and_headings_without_number_count_nothing():
    text = "# a\n" + ON + "# b\n## c\n.numbering off\n# d\n" + ON + "## e"
    assert titles(text) == ["a", "1 b", "  1.1 c", "d", "  1.2 e"]


def test_number_is_in_the_underline():
    assert render(ON + "## ab") == "0.1 ab\n------\n"


def test_number_is_shortened_with_the_title():
    printed = "1 " + "x" * 15 + "..."
    assert render(ON + "# " + "x" * 30, 20) == f"{printed}\n{'=' * 20}\n"
    assert titles(ON + "# " + "x" * 80) == ["1 " + "x" * 55 + "..."]


def test_toc_before_numbering_shows_numbers():
    assert render(f".toc\n{ON}### a") == "    0.0.1 a\n\n0.0.1 a\n"


def test_counts_run_through_blocks():
    text = (
        ON + "# a\n.box\n# b\n.end\n.quote\n## c\n.end\n"
        + columns(2, "## d", "# e") + "\n# f"
    )
    assert titles(text) == ["1 a", "2 b", "  2.1 c", "  2.2 d", "3 e", "4 f"]


def test_setting_inside_a_block_ends_with_it():
    text = f".box\n{ON}# a\n.end\n# b\n{ON}# c"
    assert titles(text) == ["1 a", "b", "2 c"]


def test_block_starts_with_the_setting_around_it():
    text = ON + ".box\n# a\n.numbering off\n# b\n.end\n# c"
    assert titles(text) == ["1 a", "b", "2 c"]


def test_setting_stays_in_the_next_column():
    text = columns(2, ".numbering on\n# a", "# b") + "\n# c"
    assert titles(text) == ["1 a", "2 b", "c"]


def test_heading_in_box_shows_number():
    text = ON + ".box\n### a\n.end"
    assert render(text, 20) == boxed(["0.0.1 a"])


def test_no_meaning_in_verbatim_and_table():
    text = ".verbatim\n.numbering on\n.end\n.table\n.numbering on\n.end\n# a"
    assert render(text).endswith("\n\na\n=\n")


def test_argument_can_be_a_value():
    assert render(".set s on\n.numbering {s}\n# a") == "1 a\n===\n"


@pytest.mark.parametrize("argument", ["", " ON", " yes", " on off", " 1"])
def test_bad_argument(argument):
    assert_text_error(
        f".numbering{argument}", "line 1: bad argument: .numbering"
    )
