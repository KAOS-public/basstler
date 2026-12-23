import pytest

from errors import TextError
from render import render


def verbatim(*lines):
    return "\n".join([".verbatim", *lines, ".end"]) + "\n"


def test_example():
    assert render(verbatim("if x:", "    .rule")) == "if x:\n    .rule\n"


def test_spaces_are_kept_and_lines_are_not_joined():
    assert render(verbatim("  a   b", "c")) == "  a   b\nc\n"


def test_blank_lines_are_kept_also_first_and_last():
    assert render(verbatim("", "a", " \t ", "", "b", "")) == "\na\n\n\nb\n\n"


def test_only_blank_line_is_printed():
    assert render(verbatim("")) == "\n"


def test_trailing_blanks_go_and_tabs_become_four_spaces():
    assert render(verbatim("\ta\tb \t ")) == "    a    b\n"


@pytest.mark.parametrize("line", [
    "# title", "- item", "+ item", ".box", ".verbatim", ".nothing",
    ".end now", " .end", "\t.end", ".END", ".ending",
])
def test_nothing_inside_has_a_meaning(line):
    printed = line.replace("\t", "    ")
    assert render(verbatim(line)) == f"{printed}\n"


def test_end_may_have_blanks_after_it():
    assert render(".verbatim \na\n.end \t \nb\n") == "a\n\nb\n"


def test_block_is_one_part_between_others():
    text = "one\n" + verbatim("a", "b") + "- two\n"
    assert render(text) == "one\n\na\nb\n\n- two\n"


def test_empty_block_prints_nothing():
    assert render(verbatim()) == ""
    assert render("a\n" + verbatim() + "b\n") == "a\n\nb\n"


def test_two_blocks_in_a_row():
    assert render(verbatim("a") + verbatim("b")) == "a\n\nb\n"


def test_alignment_does_not_apply():
    text = ".align right\n" + verbatim("a")
    assert render(text, 20) == "a\n"


def test_long_line_is_shortened():
    assert render(verbatim("x" * 20, "y" * 21), 20) == (
        "x" * 20 + "\n" + "y" * 17 + "...\n")


def test_tabs_count_as_four_characters_when_shortening():
    assert render(verbatim("\t" + "x" * 17), 20) == "    " + "x" * 13 + "...\n"


def test_inside_a_box():
    text = ".box\n" + verbatim("", " a", "b" * 17) + ".end\n"
    assert render(text, 20) == (
        "+------------------+\n"
        "|                  |\n"
        "|  a               |\n"
        "| bbbbbbbbbbbbb... |\n"
        "+------------------+\n")


@pytest.mark.parametrize("text, message", [
    (".verbatim x\n.end\n", "line 1: bad argument: .verbatim"),
    ("a\n.verbatim\n.foo\n", "line 2: not closed: .verbatim"),
    (".verbatim\n .end\n", "line 1: not closed: .verbatim"),
    (".box\n.verbatim\n.end\n", "line 1: not closed: .box"),
    (verbatim("a", "b") + ".end\n", "line 5: nothing to end"),
    (verbatim("a") + ".foo\n", "line 4: unknown directive: .foo"),
])
def test_errors(text, message):
    with pytest.raises(TextError) as error:
        render(text)
    assert str(error.value) == message
