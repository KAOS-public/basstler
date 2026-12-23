import pytest

from helpers import error_of, printed


def test_reference_is_numbered_and_note_printed_last():
    assert printed("Tea[^tea].\n.note tea Green tea only.") == [
        "Tea[1].", "", "----------", "[1] Green tea only."]


def test_numbers_follow_the_first_reference():
    text = (".note a A\n.note b B\n[^b] [^a][^b]\n- [^c] [^a]\n.note c C")
    assert printed(text) == [
        "[1] [2][1]", "", "- [3] [2]", "", "----------",
        "[1] B", "[2] A", "[3] C"]


def test_labels_ignore_case():
    assert printed("[^Tea] [^TEA]\n.note tea x")[0] == "[1] [1]"


def test_reference_in_a_further_line_of_an_item():
    assert printed("- a\nb[^x]\n.note x y")[0] == "- a b[1]"


def test_number_is_put_in_before_filling():
    text = "abcdefghijklmnop [^long]\n.note long x"
    assert printed(text, 20)[0] == "abcdefghijklmnop [1]"


def test_note_is_filled_under_its_first_word():
    text = "[^a]\n.note a one two three four five six"
    assert printed(text, 20)[2:] == [
        "----------", "[1] one two three", "    four five six"]


def test_long_word_in_a_note_is_cut():
    text = "[^a]\n.note a abcdefghijklmnopqrst"
    assert printed(text, 20)[3:] == ["[1] abcdefghijklmno-", "    pqrst"]


def test_indentation_fits_longer_numbers():
    text = "\n".join(f"[^n{i}]\n.note n{i} aaaaaaaaa bbbbbbbbbb"
                     for i in range(10))
    assert printed(text, 24)[-2:] == ["[10] aaaaaaaaa", "     bbbbbbbbbb"]


def test_notes_from_blocks_use_the_full_width_and_come_last():
    text = (".align right\n.box\n[^a]\n.note a one two three\n.end\n"
            "# end")
    output = printed(text, 20)
    assert output[1] == "|              [1] |"
    assert output[-4:] == ["===", "", "----------", "[1] one two three"]


def test_numbers_follow_input_order_across_columns():
    text = ".columns 2\n[^b]\n.next\n[^a]\n.end\n.note a A\n.note b B"
    assert printed(text)[-2:] == ["[1] B", "[2] A"]


@pytest.mark.parametrize("text", [
    "# [^a]", ".box [^a]\n.end", ".table\n[^a]\n.end",
    ".verbatim\n[^a]\n.end", ".quote [^a]\n.end", "[^2nd] [^] [^a b]",
    "[^abcdefghijklmnopqrstu]",
])
def test_stays_as_written_elsewhere(text):
    assert "[^" in "\n".join(printed(text))


def test_references_in_note_texts_stay_and_do_not_count():
    assert printed("[^a]\n.note a see [^b]")[-1] == "[1] see [^b]"


def test_unreferenced_note_is_not_printed():
    assert printed(".note a A\nx") == ["x"]


def test_values_are_put_into_labels_and_texts():
    text = ".set n tea\n[^{n}]\n.note {n} {n}"
    assert printed(text)[-1] == "[1] tea"


@pytest.mark.parametrize("line, message", [
    (".note", "bad argument: .note"),
    (".note tea", "bad argument: .note"),
    (".note 2nd x", "bad name: 2nd"),
])
def test_bad_definition(line, message):
    assert error_of(line) == f"line 1: {message}"


def test_note_given_twice():
    text = ".note tea a\n.box\n.note Tea b\n.end"
    assert error_of(text) == "line 3: note given twice: Tea"


@pytest.mark.parametrize("text, message", [
    ("a\n[^Tea] [^b]", "line 2: unknown note: Tea"),
    ("a\nb [^x]", "line 2: unknown note: x"),
    ("- a\n[^x]", "line 2: unknown note: x"),
    ("[^x]\n.box", "line 1: unknown note: x"),
    (".box\n[^x]", "line 1: not closed: .box"),
    ("[^x]\n.foo", "line 2: unknown directive: .foo"),
])
def test_unknown_note_shows_at_the_end(text, message):
    assert error_of(text) == message
