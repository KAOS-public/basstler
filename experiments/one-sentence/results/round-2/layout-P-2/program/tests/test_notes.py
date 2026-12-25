import pytest

from render import render
from test_directives import assert_text_error

LINE = "-" * 10 + "\n"


def test_example():
    text = ".note tea Green tea only.\nBuy tea[^tea].\n"
    assert render(text) == f"Buy tea[1].\n\n{LINE}[1] Green tea only.\n"


def test_numbers_follow_first_reference_not_definition():
    text = ".note a A\n.note b B\n[^b] [^a][^b]\n\n- [^c] [^a]\n.note c C"
    assert render(text) == (
        f"[1] [2][1]\n\n- [3] [2]\n\n{LINE}[1] B\n[2] A\n[3] C\n"
    )


def test_labels_ignore_case():
    assert render("[^Tea] [^TEA]\n.note tea T") == (
        f"[1] [1]\n\n{LINE}[1] T\n"
    )


@pytest.mark.parametrize("text", ["", ".note a A", "x\n.note a A"])
def test_without_references_there_is_no_part(text):
    assert LINE not in render(text)


@pytest.mark.parametrize("written", [
    "[^]", "[^ a]", "[^2a]", "[^a_b]", "[^" + "x" * 21 + "]", "[a]", "^a",
])
def test_other_brackets_stay(written):
    assert render(written) == written + "\n"


def test_reference_inside_other_brackets():
    assert render("[^[^a]]\n.note a A").startswith("[^[1]]\n")


@pytest.mark.parametrize("text", [
    "# [^x]",
    ".verbatim\n[^x]\n.end",
    ".table\n[^x]\n.end",
    ".box [^x]\n.end",
    ".quote [^x]\n.end",
    "# [^x]\n.toc",
])
def test_elsewhere_reference_stays(text):
    printed = render(text)
    assert "[^x]" in printed
    assert "[1]" not in printed


def test_reference_in_note_text_stays():
    text = "[^a]\n.note a See [^a] and [^b]."
    assert render(text) == f"[1]\n\n{LINE}[1] See [^a] and [^b].\n"


def test_number_is_put_in_before_filling():
    text = "aaaaaaaaaaaaaaa [^abcdefgh]\n.note abcdefgh n"
    assert render(text, 20).startswith("aaaaaaaaaaaaaaa [1]\n\n")


def test_note_fills_full_width_under_first_word():
    text = (".box\n.columns 2\n.align right\n[^a]\n"
            ".note a one two three four five six seven\n.end\n.end")
    assert render(text, 30).endswith(
        f"\n\n{LINE}[1] one two three four five\n    six seven\n"
    )


def test_long_word_and_two_digit_number():
    references = " ".join(f"[^n{i}]" for i in range(10))
    notes = "".join(f".note n{i} {'y' * 20}\n" for i in range(10))
    printed = render(f"{notes}{references}", 20)
    assert printed.endswith(f"[10] {'y' * 14}-\n     {'y' * 6}\n")


def test_values_are_put_into_references_and_texts():
    text = ".set v tea\n.set r [^{v}]\n{r}\n.note {v} {v}"
    assert render(text) == f"[1]\n\n{LINE}[1] tea\n"


@pytest.mark.parametrize("line", [".note", ".note tea", ".note tea \t"])
def test_label_or_text_missing(line):
    assert_text_error(line, "line 1: bad argument: .note")


def test_bad_label():
    assert_text_error(".note 2nd x", "line 1: bad name: 2nd")


def test_note_given_twice():
    assert_text_error(
        ".note tea a\n\n\n\n\n\n.note tea b", "line 7: note given twice: tea"
    )


def test_unknown_note_is_the_first_one_referred_to():
    text = "x\n[^tea]\n[^milk] [^tea]"
    assert_text_error(text, "line 2: unknown note: tea")


@pytest.mark.parametrize("text, message", [
    ("[^a]\n.foo", "line 2: unknown directive: .foo"),
    ("[^a]\n.box", "line 2: not closed: .box"),
])
def test_unknown_note_is_reported_at_the_end(text, message):
    assert_text_error(text, message)
