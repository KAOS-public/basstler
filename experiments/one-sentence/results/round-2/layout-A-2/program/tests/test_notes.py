import pytest

from layout import render
from test_boxes import assert_error

DASHES = "-" * 10


def test_example():
    text = "Tea[^tea] is good.\n.note tea Green tea only."
    assert render(text) == [
        "Tea[1] is good.", "", DASHES, "[1] Green tea only."]


def test_numbers_follow_the_first_references():
    text = (".note a A\n.note b B\n.note unused U\n"
            "[^b] [^a][^B]\n- [^c] [^a]\n.note c C")
    assert render(text) == [
        "[1] [2][1]", "", "- [3] [2]", "",
        DASHES, "[1] B", "[2] A", "[3] C"]


def test_number_is_put_in_before_filling():
    label = "a" * 15
    text = f"{'x' * 16} [^{label}]\n.note {label} n"
    assert render(text, 20)[0] == "x" * 16 + " [1]"


def test_note_is_filled_into_the_full_width():
    text = (".box\n.align right\n[^n]\n.end\n"
            ".note n aaaa bbbb cccc dddd eeee")
    assert render(text, 20)[-3:] == [
        DASHES, "[1] aaaa bbbb cccc", "    dddd eeee"]


def test_references_in_blocks_in_input_order():
    text = (".columns 2\n[^b]\n.next\n.quote\n[^a]\n.end\n.end\n"
            ".note a A\n.note b B")
    assert render(text)[-2:] == ["[1] B", "[2] A"]


@pytest.mark.parametrize("text, printed", [
    ("# [^a]", ["[^a]", "===="]),
    (".verbatim\n[^a]\n.end", ["[^a]"]),
    (".table\n[^a]\n.end", ["[^a]", "----"]),
    ("[^] [^2a] [^a b] [^a_] [a] ^a", ["[^] [^2a] [^a b] [^a_] [a] ^a"]),
])
def test_stays_as_written(text, printed):
    assert render(text) == printed


def test_box_title_and_author_stay_as_written():
    printed = render(".box [^a]\n.end\n.quote [^b]\n.end")
    assert printed[0].startswith("+- [^a] -")
    assert printed[-1].endswith("-- [^b]")
    assert DASHES not in printed


def test_note_text_stays_as_written_but_gets_values():
    text = ".set v V\n.note a {v} [^a] [^none]\n[^a]"
    assert render(text)[-1] == "[1] V [^a] [^none]"


def test_reference_made_by_a_value():
    text = ".set r [^a]\n{r}\n.note a A"
    assert render(text) == ["[1]", "", DASHES, "[1] A"]


def test_definition_without_reference_prints_nothing():
    assert render("x\n.note a A\ny") == ["x", "", "y"]


@pytest.mark.parametrize("line", [".note", ".note a", ".note 2"])
def test_label_or_text_missing(line):
    assert_error(line, "line 1: bad argument: .note")


def test_bad_label():
    assert_error(".note 2a text", "line 1: bad name: 2a")


def test_note_given_twice():
    assert_error("\n" * 5 + ".note tea a\n.note tea b",
                 "line 7: note given twice: tea")
    assert_error(".note tea a\n.note TEA b", "line 2: note given twice: TEA")


@pytest.mark.parametrize("text", [
    "a\n[^tea]", "- a\n  [^tea]\n[^tea] [^milk]", "a\nb [^tea]\nc",
])
def test_unknown_note(text):
    assert_error(text, "line 2: unknown note: tea")


def test_unknown_note_comes_after_other_errors():
    assert_error("[^a]\n.foo", "line 2: unknown directive: .foo")
    assert_error("[^a]\n.box", "line 2: not closed: .box")
