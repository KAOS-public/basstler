import pytest

from directives import Note, read_directive
from helpers import error_of
from render import render

RULE = "-" * 10


def notes_part(*lines):
    return "\n".join(["", RULE, *lines]) + "\n"


def test_note_is_read():
    assert read_directive(".note tea  Green   tea only.", 1) == Note(
        "tea", "Green tea only.")


def test_reference_is_numbered_and_note_printed_last():
    text = ".note tea Green tea only.\nDrink tea[^tea]."
    assert render(text) == "Drink tea[1].\n" + notes_part(
        "[1] Green tea only.")


@pytest.mark.parametrize("line", [".note", ".note tea", ".note tea  ",
                                  ".note 2nd"])
def test_label_and_text_are_needed(line):
    assert error_of(line) == "line 1: bad argument: .note"


def test_label_has_to_be_a_name():
    assert error_of(".note 2nd text") == "line 1: bad name: 2nd"


def test_notes_are_numbered_by_first_reference():
    text = (".note a A.\n.note b B.\n.note unused U.\n"
            "[^b] [^a] [^B][^A]\n.note c C.\n[^c]")
    assert render(text) == "[1] [2] [1][2]\n\n[3]\n" + notes_part(
        "[1] B.", "[2] A.", "[3] C.")


def test_definitions_alone_print_nothing():
    assert render(".note a A.") == ""
    assert render("x\n.note a A.") == "x\n"


@pytest.mark.parametrize("written", [
    "[^]", "[^ a]", "[^2nd]", "[^a b]", "[^a_]", "[a]", "^a", "[^a",
    "[^" + "a" * 21 + "]",
])
def test_other_brackets_stay_as_written(written):
    assert render(written) == written + "\n"


def test_innermost_brackets_are_the_reference():
    assert render("[^[^a]]\n.note a A.").startswith("[^[1]]\n")


def test_references_in_list_items_and_blocks():
    text = (".note a A.\n.note b B.\n.box\n- x[^b]\n  y[^a]\n.end\n"
            ".quote\n[^a]\n.end")
    printed = render(text, width=20)
    assert "- x[1] y[2]" in printed
    assert "> [2]" in printed
    assert printed.endswith(notes_part("[1] B.", "[2] A."))


@pytest.mark.parametrize("text", [
    "# [^a]", ".box [^a]\n.end", ".quote [^a]\n.end", ".table\n[^a]\n.end",
    ".verbatim\n[^a]\n.end", ".toc\n# [^a]",
])
def test_references_elsewhere_stay_as_written(text):
    printed = render(text)
    assert "[^a]" in printed
    assert RULE not in printed.splitlines()


def test_reference_in_a_note_text_stays():
    text = ".note a See [^b] and [^a].\n[^a]"
    assert render(text).endswith(notes_part("[1] See [^b] and [^a]."))


def test_number_is_put_in_before_filling():
    text = "a" * 16 + "[^tea]\n.note tea T."
    assert render(text, width=20).startswith("a" * 16 + "[1]\n")


def test_note_is_filled_into_the_full_width_without_alignment():
    text = (".align right\n.box\n[^a]\n.note a one two three four five six"
            " seven\n.end")
    assert render(text, width=20).endswith(
        notes_part("[1] one two three", "    four five six", "    seven"))


def test_long_word_in_a_note_is_cut():
    text = "[^a]\n.note a " + "x" * 20
    assert render(text, width=20).endswith(
        notes_part("[1] " + "x" * 15 + "-", "    " + "x" * 5))


def test_further_lines_of_a_two_digit_note_start_under_its_first_word():
    labels = "abcdefghij"
    text = "".join(f"[^{label}]\n.note {label} t\n" for label in labels[:-1])
    text += "[^j]\n.note j " + "word " * 4
    assert render(text, width=20).endswith(
        "[10] word word word\n     word\n")


def test_values_are_put_into_references_and_texts():
    text = (".set l tea\n.set v green\n.note {l} {v}\n.set v black\n"
            "[^{l}]")
    assert render(text) == "[1]\n" + notes_part("[1] green")


def test_note_ends_paragraphs_and_lists():
    assert render("+ x\n.note a A.\n+ y") == "1. x\n\n1. y\n"


def test_label_defined_again_is_an_error():
    text = "\n" * 5 + ".note Tea x\n.note tea y"
    assert error_of(text) == "line 7: note given twice: tea"


def test_first_reference_without_a_note_is_reported():
    assert error_of("x\n[^Tea] [^b]\n[^tea]") == "line 2: unknown note: Tea"


def test_unknown_note_is_reported_at_the_end_of_the_text():
    assert error_of("[^a]\n.foo") == "line 2: unknown directive: .foo"
    assert error_of("[^a]\n.box") == "line 2: not closed: .box"
