import pytest

from helpers import error_of, printed


def table(*rows):
    return "\n".join([".table", *rows, ".end"]) + "\n"


def test_prints_the_example():
    assert printed(table("Item|Price", "Tea|2.50")) == [
        "Item  Price", "----  -----", "Tea    2.50"]


def test_blanks_in_cells_are_tidied():
    assert printed(table(" \ta  \t b \t|  c ")) == ["a b  c", "---  -"]


def test_short_rows_get_empty_cells():
    assert printed(table("a", "b|c|d", "e")) == [
        "a", "-  -  -", "b  c  d", "e"]


def test_a_bar_alone_is_a_row_of_two_empty_cells():
    assert printed(table("|")) == ["", "-  -"]


def test_blank_lines_are_no_rows():
    assert printed(table("", "a", " \t", "b")) == ["a", "-", "b"]


@pytest.mark.parametrize("line", [
    "# h", "- item", ".box", ".table", ".verbatim", ".next", " .end",
    ".end x", ".ending",
])
def test_every_other_line_is_a_row(line):
    assert printed(table(line))[0] == line.strip()


def test_end_may_have_blanks_after_it():
    assert printed(".table \na\n.end \t\nb") == ["a", "-", "", "b"]


@pytest.mark.parametrize("content", [[], ["", "  "]])
def test_without_rows_nothing_is_printed(content):
    assert printed("a\n" + table(*content) + "b") == ["a", "", "b"]


@pytest.mark.parametrize("cells", [["1"], ["-2", "", "3.25"], ["007"]])
def test_columns_of_numbers_stand_right(cells):
    rows = [f"{cell}|x" for cell in cells]
    lines = printed(table("heading|x", *rows))
    assert lines[0] == "heading  x"
    assert lines[2] == f"{cells[0]:>7}  x"


@pytest.mark.parametrize("cell", [
    "+1", "1.", ".5", "1,5", "1e3", "-", "--1", "1 2", "x",
])
def test_other_columns_stand_left(cell):
    assert printed(table("heading", "1", cell))[2:] == ["1", cell]


@pytest.mark.parametrize("below", [[], ["|x"]])
def test_a_column_without_numbers_below_stands_left(below):
    assert printed(table("1|long", *below))[0] == "1  long"


def test_the_first_row_does_not_decide():
    assert printed(table("name", "1")) == ["name", "----", "   1"]


def test_the_widest_column_shrinks_the_rightmost_first():
    assert printed(table("abcdef|ghijkl"), 13) == [
        "abcdef  gh...", "------  -----"]
    assert printed(table("abcdefgh|ij"), 8) == ["a...  ij", "----  --"]


def test_narrow_columns_hold_dots():
    assert printed(table("ab|cd|ef"), 8) == ["ab  .  .", "--  -  -"]


def test_shortened_numbers_still_stand_right():
    assert printed(table("n|t", "123456789|abc"), 10)[2] == "12...  abc"


def test_three_columns_fit_into_8_but_four_do_not():
    assert printed(table("a|b|c"), 8) == ["a  b  c", "-  -  -"]
    assert error_of("x\n\n" + table("a|b|c|d"), 8) == "line 3: too narrow"


def test_too_narrow_is_reported_at_the_end_only():
    assert error_of(".table\na|b|c|d\n", 8) == "line 1: not closed: .table"


def test_values_are_put_into_rows_and_may_close_the_table():
    text = ".set x a|b\n.set e .end\n.table\n{x}\n{e}\nz"
    assert printed(text) == ["a  b", "-  -", "", "z"]


def test_takes_the_room_of_a_box_and_of_columns():
    assert printed(".box\n" + table("abcdefghij") + ".end", 12) == [
        "+----------+", "| abcde... |", "| -------- |", "+----------+"]
    text = ".columns 2\n" + table("abcdefghij") + ".next\nz\n.end"
    assert printed(text, 19) == ["abcde...   z", "--------"]


@pytest.mark.parametrize("text, message", [
    (".table x\n.end", "line 1: bad argument: .table"),
    ("a\n.table\n.foo", "line 2: not closed: .table"),
    (".box\n.table\n.end", "line 1: not closed: .box"),
    (table("a", "b") + ".end", "line 5: nothing to end"),
    (table("a") + ".foo", "line 4: unknown directive: .foo"),
])
def test_reports_errors(text, message):
    assert error_of(text) == message
