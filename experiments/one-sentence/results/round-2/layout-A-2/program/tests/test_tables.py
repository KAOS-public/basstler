import pytest

from directives import TextError
from layout import render


def table(*rows, width=60):
    return render("\n".join([".table", *rows, ".end"]), width)


def assert_error(text, message, width=20):
    with pytest.raises(TextError) as error:
        render(text, width)
    assert str(error.value) == message


def test_example():
    assert table("Item|Price", "Tea|2.50") == [
        "Item  Price", "----  -----", "Tea    2.50"]


def test_cells_are_trimmed_and_blank_lines_dropped():
    assert table("", "  a \t  b  |c", " \t ", "d|  e   f ") == [
        "a b  c", "---  ---", "d    e f"]


@pytest.mark.parametrize("row", [
    "# T", "- item", ".box", ".table", ".verbatim", ".next", " .end",
    ".end x", ".End",
])
def test_every_other_line_is_a_row(row):
    assert table(row, width=20)[0] == row.strip()


def test_bar_alone_is_a_row_of_two_empty_cells():
    assert table("|") == ["", "-  -"]


def test_short_rows_get_empty_cells():
    assert table("a", "b|c|d", "e") == [
        "a", "-  -  -", "b  c  d", "e"]


@pytest.mark.parametrize("end", [".end", ".end \t "])
def test_text_goes_on_after_the_end(end):
    assert render(f"x\n.table\na\n{end}\n- y") == [
        "x", "", "a", "-", "", "- y"]


@pytest.mark.parametrize("rows", ["", "\n  \n"])
def test_without_rows_nothing_is_printed(rows):
    assert render(f"a\n.table\n{rows}.end\nb") == ["a", "", "b"]


@pytest.mark.parametrize("below", [["1"], ["-12", "", "0.5"]])
def test_numbers_stand_right(below):
    assert table("Number", *[f"{cell}|" for cell in below])[0] == "Number"
    assert table("N|x", "100|", *[f"{cell}|" for cell in below])[0] == (
        "  N  x")


@pytest.mark.parametrize("cell", [
    "1.", ".5", "+1", "1,5", "--1", "1e3", "1 000", "-", "a", "\u0663",
])
def test_other_cells_make_a_column_stand_left(cell):
    assert table("Heading", "1", cell)[2] == "1"


@pytest.mark.parametrize("rows", [["Heading"], ["Heading|x", "|y"]])
def test_column_without_a_number_stands_left(rows):
    assert table(*rows)[0].startswith("Heading")


def test_widest_column_is_narrowed_the_rightmost_first():
    assert table("a" * 10 + "|" + "b" * 10, width=19) == [
        "a" * 6 + "...  " + "b" * 5 + "...", "-" * 9 + "  " + "-" * 8]


def test_only_the_widest_column_is_narrowed():
    assert table("ab|" + "c" * 30, width=20) == [
        "ab  " + "c" * 13 + "...", "--  " + "-" * 16]


def test_shortened_numbers_still_stand_right():
    assert table("n|m", "1" * 20 + "|2", width=12) == [
        "        n  m", "---------  -", "111111...  2"]


def test_room_is_that_of_the_block_around():
    assert render(".box\n.table\n" + "x" * 30 + "\n.end\n.end", 12) == [
        "+----------+",
        "| xxxxx... |",
        "| -------- |",
        "+----------+",
    ]


def test_alignment_does_not_move_the_table():
    assert render(".align right\n.table\na\n.end", 20) == ["a", "-"]


def test_values_are_put_in_before_cells_are_split():
    text = ".set v 1|2\n.set e .end\n.table\n{v}\n{e}\n.end"
    assert render(text) == ["1     2", "----  -", ".end"]


def test_all_one_wide_just_fits():
    # Seven columns of 1 need 19 characters.
    assert table("|".join(["ab"] * 7), width=19) == [
        "  ".join(["."] * 7), "  ".join(["-"] * 7)]


@pytest.mark.parametrize("text, message", [
    ("a\n\n.table\n" + "|" * 7 + "\nb\n.end", "line 3: too narrow"),
    (".table x\n.end", "line 1: bad argument: .table"),
    ("a\n.table\nb", "line 2: not closed: .table"),
    (".table\n" + "|" * 7, "line 1: not closed: .table"),
    (".table\n.end\n.end", "line 3: nothing to end"),
])
def test_errors(text, message):
    assert_error(text, message)
