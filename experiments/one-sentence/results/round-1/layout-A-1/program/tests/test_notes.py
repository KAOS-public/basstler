import pytest

from test_boxes import assert_error
from test_render import render

LINE = "-" * 10


def test_example():
    text = "Tea[^tea] is nice.\n.note tea Green tea only."
    assert render(text) == f"Tea[1] is nice.\n\n{LINE}\n[1] Green tea only.\n"


def test_numbers_follow_first_references_not_definitions():
    text = ".note a A\n.note b B\n.note c unused\n[^b] [^a][^b]\n\n- [^a]"
    assert render(text) == (
        f"[1] [2][1]\n\n- [2]\n\n{LINE}\n[1] B\n[2] A\n"
    )


def test_order_of_input_across_columns_and_blocks():
    text = (
        ".columns 2\n[^b]\n.next\n.box\n+ [^a]\n.end\n.end\n"
        ".note a A\n.note b B"
    )
    assert render(text).endswith(f"\n\n{LINE}\n[1] B\n[2] A\n")


def test_labels_ignore_case():
    text = "[^Tea] [^TEA]\n.note tea x"
    assert render(text) == f"[1] [1]\n\n{LINE}\n[1] x\n"


def test_note_defined_inside_a_block():
    text = "[^a]\n.box\n.note a x\n.end"
    assert render(text).endswith(f"{LINE}\n[1] x\n")


@pytest.mark.parametrize("text", ["", ".note a x", "x\n.note a x"])
def test_without_references_there_is_no_last_part(text):
    assert LINE not in render(text)


@pytest.mark.parametrize(
    "written", ["[^]", "[^2a]", "[^a b]", "[^a_]", "[a]", "[^" + "n" * 21 + "]"]
)
def test_not_a_reference(written):
    assert render(written) == f"{written}\n"


@pytest.mark.parametrize(
    "text",
    [
        "# [^a]",
        ".box [^a]\n.end",
        ".quote [^a]\nx\n.end",
        ".table\n[^a]\n.end",
        ".verbatim\n[^a]\n.end",
        ".toc\n# [^a]",
    ],
)
def test_stays_as_written_elsewhere(text):
    printed = render(text)
    assert "[^a]" in printed
    assert LINE not in printed.splitlines()


def test_stays_as_written_in_note_texts():
    text = "[^a]\n.note a see [^b] and [^a]"
    assert render(text).endswith("\n[1] see [^b] and [^a]\n")


def test_number_is_put_in_before_filling():
    text = "abcdefghijklmnop [^long-label]\n.note long-label x"
    printed = render(text, "--width", "20")
    assert printed.startswith("abcdefghijklmnop [1]\n\n")


def test_note_is_filled_under_its_first_word():
    text = "[^a]\n.note a one two three four five " + "x" * 20
    assert render(text, "--width", "20").split(f"{LINE}\n")[1] == (
        "[1] one two three\n    four five\n"
        f"    {'x' * 15}-\n    xxxxx\n"
    )


def test_note_is_not_aligned():
    text = ".align right\n[^a]\n.note a x"
    assert render(text).endswith(f"{LINE}\n[1] x\n")


def test_values_in_references_and_texts():
    text = ".set v tea\n[^{v}]\n.note {v} {v}\n.set v coffee"
    assert render(text).endswith(f"{LINE}\n[1] tea\n")


def test_note_ends_a_paragraph():
    assert render("one\n.note a x\ntwo") == "one\n\ntwo\n"


@pytest.mark.parametrize(
    "line", [".note", ".note tea", ".note tea  \t", ".note 2nd", ".note a \x1f"]
)
def test_missing_label_or_text(line):
    assert_error(line, "line 1: bad argument: .note")


def test_bad_label():
    assert_error(".note 2nd x", "line 1: bad name: 2nd")


def test_note_given_twice():
    text = ".note tea a\n\n\n\n\n\n.note tea b"
    assert_error(text, "line 7: note given twice: tea")


def test_unknown_note_is_the_first_one_referred_to():
    text = "x\n- [^tea]\n[^milk] [^tea]"
    assert_error(text, "line 2: unknown note: tea")


@pytest.mark.parametrize(
    "rest, message",
    [
        (".nope", "line 2: unknown directive: .nope"),
        (".box", "line 2: not closed: .box"),
    ],
)
def test_unknown_note_is_told_at_the_end(rest, message):
    assert_error(f"[^a]\n{rest}", message)
