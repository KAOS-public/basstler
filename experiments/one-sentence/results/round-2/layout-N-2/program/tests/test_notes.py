import pytest

from test_boxes import box, narrow
from test_render import rendered, run

RULE = "-" * 10


def noted(body, *notes):
    """Return the output of `body` followed by the list of `notes`."""
    listed = "".join(f"[{at}] {note}\n" for at, note in enumerate(notes, 1))
    return f"{body}\n\n{RULE}\n{listed}"


def test_reference_and_note():
    text = ".note tea Green tea only.\nDrink[^tea]."
    assert rendered(text) == noted("Drink[1].", "Green tea only.")


def test_numbers_follow_first_references_not_definitions():
    text = (".note a A\n.note b B\n.note c C\nx[^b][^a]\n\n- y[^c] [^b]\n"
            "  [^a]\n+ z[^a]")
    assert rendered(text) == noted(
        "x[1][2]\n\n- y[3] [1] [2]\n1. z[2]", "B", "A", "C"
    )


def test_labels_ignore_case_and_may_come_from_values():
    text = ".set n TEA\n[^{n}] [^Tea]\n.note tea x"
    assert rendered(text) == noted("[1] [1]", "x")


def test_number_is_put_in_before_filling():
    label = "a" * 20
    text = f"abcdefghijklmnop [^{label}]\n.note {label} x"
    result = run(text, "render", "--width", "20")
    assert result.stdout == noted("abcdefghijklmnop [1]", "x")


def test_note_is_filled_into_the_full_width():
    text = ".quote\n[^a]\n.note a one two three four five six\n.end"
    result = run(text, "render", "--width", "20")
    assert result.stdout.endswith(
        f"\n\n{RULE}\n[1] one two three\n    four five six\n"
    )


def test_long_word_in_a_note_is_cut():
    result = run(f"[^a]\n.note a {'x' * 20}", "render", "--width", "20")
    assert result.stdout == noted("[1]", "x" * 15 + "-\n    xxxxx")


def test_note_text_keeps_references_and_takes_values():
    text = ".set v old\n.note a  {v} \t [^b]\n.set v new\n[^a]"
    assert rendered(text) == noted("[1]", "old [^b]")


def test_note_defined_in_a_block_holds_everywhere():
    text = "[^a]\n.box\n.note a x\n.end"
    assert narrow(text).stdout.startswith("[1]\n\n+")
    assert narrow(text).stdout.endswith(f"{RULE}\n[1] x\n")


def test_references_in_blocks():
    text = ".box\n[^a]\n.end\n.note a x"
    assert narrow(text).stdout == box("[1]") + f"\n{RULE}\n[1] x\n"


@pytest.mark.parametrize("text", [
    "# [^a]",
    ".verbatim\n[^a]\n.end",
    ".table\n[^a]\n.end",
    ".box [^a]\n.end",
    ".quote [^a]\n.end",
    "[^] [^2nd] [^a b] [^" + "a" * 21 + "] [a] ^a",
])
def test_elsewhere_it_stays_as_written(text):
    output = rendered(text + "\n.note a x")
    assert "[1]" not in output
    assert RULE + "\n[" not in output
    assert "[" in output


def test_notes_without_references_print_nothing():
    assert rendered(".note a x") == ""


@pytest.mark.parametrize("text, error", [
    (".note", "line 1: bad argument: .note"),
    (".note tea", "line 1: bad argument: .note"),
    (".note 2nd", "line 1: bad argument: .note"),
    (".note 2nd x", "line 1: bad name: 2nd"),
    ("\n" * 5 + ".note tea a\n.note tea b", "line 7: note given twice: tea"),
    (".note tea a\n.note Tea b\n.foo", "line 2: note given twice: Tea"),
    ("a\n[^tea]", "line 2: unknown note: tea"),
    ("a\n- b\n  [^Tea] [^x]\n[^tea]", "line 3: unknown note: Tea"),
    (".note a x\n[^a]\n[^b]\n[^c]", "line 3: unknown note: b"),
    ("[^tea]\n.foo", "line 2: unknown directive: .foo"),
    ("[^tea]\n.box", "line 1: unknown note: tea"),
    (".box\n[^tea]", "line 1: not closed: .box"),
])
def test_error(text, error):
    result = narrow(text)
    assert result.returncode == 1
    assert result.stdout == error + "\n"
