import pytest
from test_boxes import boxed
from test_directives import assert_text_error
from test_render import run

from render import render


def table(*rows):
    return "".join(line + "\n" for line in [".table", *rows, ".end"])


def printed(*lines):
    return "".join(line + "\n" for line in lines)


def test_example():
    result = run(["render"], table("Item | Price", "Tea | 2.50"))
    expected = printed("Item  Price", "----  -----", "Tea    2.50")
    assert (result.returncode, result.stdout) == (0, expected.encode())


@pytest.mark.parametrize("rows", [[], ["", " \t "]])
def test_table_without_rows_prints_nothing(rows):
    assert render(table(*rows)) == ""
    assert render("a\n" + table(*rows) + "b") == "a\n\nb\n"


def test_blanks_around_and_inside_cells():
    text = table("\t a \t  b |c", "", "d|  e  ")
    assert render(text) == printed("a b  c", "---  -", "d    e")


def test_short_rows_get_empty_cells():
    text = table("a", "b|c|d", "e")
    assert render(text) == printed("a", "-  -  -", "b  c  d", "e")


@pytest.mark.parametrize("row, lines", [
    ("|", ["", "-  -"]),
    ("a||b", ["a     b", "-  -  -"]),
    ("|a|", ["   a", "-  -  -"]),
])
def test_empty_cells(row, lines):
    assert render(table(row)) == printed(*lines)


@pytest.mark.parametrize("row", [
    "# T", "- i", "+ i", ".rule", ".foo", ".table", ".verbatim", ".next",
    ".set a b", " .end", ".end x", ".ending", ".END",
])
def test_every_other_line_is_a_row(row):
    cell = row.strip()
    assert render(table(row)) == printed(cell, "-" * len(cell))


@pytest.mark.parametrize("closing", [".end", ".end  ", ".end\t", ".end\r"])
def test_end_may_have_blanks_after_it(closing):
    assert render(f".table\na\n{closing}\nb") == "a\n-\n\nb\n"


def test_values_are_put_into_rows():
    text = ".set v x|y\n" + table("{v}", "{v}{{w}")
    assert render(text) == printed("x  y", "-  ----", "x  y{w}")


@pytest.mark.parametrize("cells", [
    ["1"], ["-2"], ["3.25"], ["007", "", "-0.5"], ["", "4"],
])
def test_number_column_stands_right(cells):
    lines = render(table("head|x", *(f"{cell}|x" for cell in cells)))
    expected = [f"{cell:>4}  x".rstrip() for cell in ["head", *cells]]
    expected.insert(1, "----  -")
    assert lines == printed(*expected)


@pytest.mark.parametrize("cell", [
    "a", "+1", "1.", ".5", "1,5", "--1", "-", "1e3", "²", "٣",
])
def test_other_column_stands_left(cell):
    text = table("head", "1", cell)
    assert render(text) == printed("head", "----", "1", cell)


def test_digits_with_a_blank_between_are_no_number():
    assert render(table("head", "1 000")) == printed("head", "-----", "1 000")


def test_head_alone_does_not_make_a_column_stand_right():
    assert render(table("1|head", "|")) == printed("1  head", "-  ----", "")


def test_column_of_empty_cells_stands_left():
    assert render(table("a|bb|c", "x||y")) == printed(
        "a  bb  c", "-  --  -", "x      y"
    )


def test_widest_column_loses_characters():
    text = table("a" * 30 + "|bb")
    assert render(text, 20) == printed(
        "a" * 13 + "...  bb", "-" * 16 + "  --"
    )


def test_of_several_widest_the_rightmost_loses_first():
    text = table("a" * 10 + "|" + "b" * 10)
    assert render(text, 21) == printed(
        "a" * 10 + "  " + "b" * 6 + "...", "-" * 10 + "  " + "-" * 9
    )


def test_very_narrow_columns_show_dots():
    text = table("|".join(["ab"] * 7))
    assert render(text, 20) == printed(
        "ab  .  .  .  .  .  .", "--  -  -  -  -  -  -"
    )


def test_shortened_number_column_stands_right():
    text = table("h|" + "x" * 20, "123456789012345678|")
    assert render(text, 20) == printed(
        " " * 8 + "h  " + "x" * 6 + "...",
        "-" * 9 + "  " + "-" * 9,
        "123456...",
    )


def test_most_columns_that_fit():
    row = "|".join("abcdefg")
    assert render(table(row), 20).startswith("a  b  c  d  e  f  g\n")


def test_too_narrow():
    text = "a\n\n" + table("x", "|" * 20) + ".foo"
    assert_text_error(text, "line 3: too narrow")
    result = run(["render", "--width", "20"], text)
    assert (result.returncode, result.stdout) == (1, b"line 3: too narrow\n")


def test_table_is_a_part_of_its_own():
    text = "a\n" + table("b") + table("c") + "d"
    assert render(text) == "a\n\nb\n-\n\nc\n-\n\nd\n"


def test_alignment_does_not_apply_but_stays():
    text = ".align right\n" + table("v") + "p"
    assert render(text, 20) == "v\n-\n\n" + " " * 19 + "p\n"


def test_room_is_that_of_the_box():
    text = ".box\n" + table("x" * 30) + ".end"
    assert render(text, 20) == boxed(["x" * 13 + "...", "-" * 16])


def test_room_is_that_of_the_column():
    text = ".columns 2\n" + table("x" * 30) + ".next\nb\n.end"
    assert render(text, 21) == printed("x" * 6 + "...   b", "-" * 9)


def test_columns_of_width_one_may_fill_the_room():
    # Seven columns and their gaps take exactly 19 characters.
    text = table("|".join(["ab"] * 7))
    boxes = ".box\n.box\n" + text + ".end\n.end"
    with pytest.raises(Exception, match="^line 3: too narrow$"):
        render(boxes, 20)
    assert render(text, 20)


@pytest.mark.parametrize("text, message", [
    (".table x\n.end", "line 1: bad argument: .table"),
    ("a\n.table\nb", "line 2: not closed: .table"),
    (".box\n.table\n.end", "line 1: not closed: .box"),
    (".table\n.end\n.end", "line 3: nothing to end"),
    (".table\n.end\n.foo", "line 3: unknown directive: .foo"),
])
def test_errors(text, message):
    assert_text_error(text, message)
