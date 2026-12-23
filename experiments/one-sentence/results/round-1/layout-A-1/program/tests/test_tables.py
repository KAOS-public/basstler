import pytest

from test_boxes import EDGE, assert_error, narrow, row
from test_render import render


def table(*rows):
    return "\n".join([".table", *rows, ".end"])


def test_example():
    text = table("Item|Price", "Tea|2.50")
    assert render(text) == "Item  Price\n----  -----\nTea    2.50\n"


def test_blanks_in_cells_and_blank_lines():
    text = table("", " a \t  b |\tc ", " \t ", "d|e")
    assert render(text) == "a b  c\n---  -\nd    e\n"


@pytest.mark.parametrize(
    "line",
    ["# h", "- i", "+ i", ".box", ".table", ".foo", ".next", " .end",
     ".end x", ".End"],
)
def test_every_other_line_is_a_row(line):
    assert render(table(line)) == f"{line.strip()}\n{'-' * len(line.strip())}\n"


@pytest.mark.parametrize("end", [".end", ".end \t ", ".end\r"])
def test_end_line(end):
    assert render(f".table\na\n{end}\nb") == "a\n-\n\nb\n"


def test_separator_alone_is_a_row_of_two_empty_cells():
    assert render(table("|")) == "\n-  -\n"


def test_short_rows_get_empty_cells():
    printed = render(table("a", "b|c|d", "e|f"))
    assert printed == "a\n-  -  -\nb  c  d\ne  f\n"


@pytest.mark.parametrize("number", ["0", "-12", "3.25", "-0.5", "007"])
def test_numbers_stand_right_with_their_first_row(number):
    printed = render(table("n|x", f"{number}|y", "|z", "1234567|w"))
    assert printed.splitlines() == [
        f"{'n':>7}  x",
        "-------  -",
        f"{number:>7}  y",
        f"{'':7}  z",
        "1234567  w",
    ]


@pytest.mark.parametrize(
    "cell", ["+1", "1.", ".5", "1,5", "1e3", "--1", "-", "1 000", "a"]
)
def test_what_is_not_a_number_stands_left(cell):
    printed = render(table("heading", "1", cell)).splitlines()
    assert printed[2:] == ["1", cell]


@pytest.mark.parametrize("rows", [("1",), ("aaa|1", "b|"), ("aaa", "")])
def test_column_without_numbers_below_stands_left(rows):
    assert render(table(*rows)).startswith(rows[0].split("|")[0])
    assert not render(table(*rows)).startswith(" ")


def test_widest_columns_lose_characters_the_rightmost_first():
    printed = render(table("a" * 12 + "|" + "b" * 12), "--width", "21")
    assert printed == "aaaaaaa...  bbbbbb...\n----------  ---------\n"


def test_narrower_column_is_kept_while_another_is_wider():
    printed = render(table("abc|" + "d" * 30), "--width", "20")
    assert printed == f"abc  {'d' * 12}...\n---  {'-' * 15}\n"


def test_cut_number_stands_right():
    printed = render(table("n", "1" * 25), "--width", "20").splitlines()
    assert printed[2] == "1" * 17 + "..."


def test_all_columns_one_wide_just_fit():
    printed = render(table("|".join("abcdefg")), "--width", "20")
    assert printed == "a  b  c  d  e  f  g\n-  -  -  -  -  -  -\n"


def test_too_narrow_is_reported_with_the_first_line():
    wide = "|".join("abcdefgh")
    assert_error(f"x\n\n{table(wide)}\n.foo", "line 3: too narrow")


def test_too_narrow_only_at_the_end():
    wide = "|".join("abcdefgh")
    assert_error(f".table\n{wide}", "line 1: not closed: .table")


@pytest.mark.parametrize("rows", [(), ("", "  ")])
def test_without_rows_nothing_is_printed(rows):
    assert render(f"a\n{table(*rows)}\nb") == "a\n\nb\n"


def test_table_is_one_part_that_ends_lists():
    text = f"+ a\n{table('x')}\n+ b"
    assert render(text) == "1. a\n\nx\n-\n\n1. b\n"


def test_alignment_does_not_move_the_table():
    assert render(".align right\n" + table("a")) == "a\n-\n"


def test_in_a_box_the_room_is_smaller():
    text = f".box\n{table('a' * 20)}\n.end"
    assert narrow(text) == [
        EDGE, row("a" * 13 + "..."), row("-" * 16), EDGE,
    ]


def test_in_columns():
    text = f".columns 2\n{table('a|1')}\n.next\nz\n.end"
    assert narrow(text) == [f"{'a  1':8}   z", "-  -"]


def test_values_are_put_into_rows():
    text = ".set v x|y\n" + table("{v}")
    assert render(text) == "x  y\n-  -\n"


def test_line_with_value_is_read_as_written():
    assert render(".set v .end\n.table\na\n{v}") == "a\n-\n"


@pytest.mark.parametrize(
    "text, message",
    [
        (".table x", "line 1: bad argument: .table"),
        ("a\n.table\nb", "line 2: not closed: .table"),
        (".box\n.table\n.end", "line 1: not closed: .box"),
        (".table\n.end\n.end", "line 3: nothing to end"),
    ],
)
def test_errors(text, message):
    assert_error(text, message)
