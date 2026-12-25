import pytest

from test_boxes import box, narrow
from test_render import rendered


def test_example():
    text = ".toc\n.numbering on\n### Tea\n# Food\n### Bread\n"
    assert rendered(text) == (
        "    0.0.1 Tea\n1 Food\n    1.0.1 Bread\n\n"
        "0.0.1 Tea\n\n1 Food\n======\n\n1.0.1 Bread\n"
    )


def test_counts_of_deeper_levels_start_over():
    text = ".numbering on\n# a\n## b\n### c\n## d\n### e\n# f\n### g\n## h"
    assert rendered(f".toc\n{text}").startswith(
        "1 a\n  1.1 b\n    1.1.1 c\n  1.2 d\n    1.2.1 e\n"
        "2 f\n    2.0.1 g\n  2.1 h\n\n"
    )


def test_off_at_start_and_counts_go_on_after_off():
    text = "### a\n.numbering on\n### b\n.numbering off\n# c\n### d\n"
    text += ".numbering on\n### e"
    assert rendered(text) == "a\n\n0.0.1 b\n\nc\n=\n\nd\n\n0.0.2 e\n"


def test_setting_is_undone_at_end_but_counts_are_not():
    text = (".box\n.numbering on\n### a\n.end\n### b\n"
            ".numbering on\n### c")
    assert narrow(text).stdout == box("0.0.1 a") + "\nb\n\n0.0.2 c\n"


def test_block_starts_with_the_setting_around_it():
    text = (".numbering on\n.box\n### a\n.numbering off\n### b\n.end\n"
            "### c")
    assert narrow(text).stdout == box("0.0.1 a", "", "b") + "\n0.0.2 c\n"


def test_columns_carry_the_setting_and_count_in_input_order():
    text = ".columns 2\n.numbering on\n### a\n.next\n### b\n.end"
    assert rendered(text) == "0.0.1 a".ljust(28) + "   0.0.2 b\n"


def test_number_is_shortened_with_the_title():
    result = narrow(f".numbering on\n# {'x' * 30}")
    assert result.stdout == "1 " + "x" * 15 + "...\n" + "=" * 20 + "\n"


def test_numbering_ends_a_paragraph():
    assert rendered("a\n.numbering on\nb") == "a\n\nb\n"


def test_headings_in_verbatim_text_are_not_counted():
    text = ".numbering on\n.verbatim\n# a\n.end\n# b"
    assert rendered(text) == "# a\n\n1 b\n===\n"


@pytest.mark.parametrize("argument", ["", "ON", "yes", "on off", "1"])
def test_bad_argument(argument):
    result = narrow(f"a\n.numbering {argument}")
    assert result.returncode == 1
    assert result.stdout == "line 2: bad argument: .numbering\n"
