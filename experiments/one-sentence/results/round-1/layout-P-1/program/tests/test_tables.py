import pytest

from helpers import error_of
from render import render
from tables import column_widths, split_cells, stands_right


def table(*rows):
    return "\n".join([".table", *rows, ".end"])


def printed(*rows, width=60):
    return render(table(*rows), width).splitlines()


def test_table_is_printed_as_in_the_requirement():
    assert printed("Item|Price", "Tea|2.50") == [
        "Item  Price",
        "----  -----",
        "Tea    2.50",
    ]


@pytest.mark.parametrize("line, cells", [
    ("a", ["a"]),
    ("|", ["", ""]),
    ("  a \t b  |\tc ", ["a b", "c"]),
    ("|a||", ["", "a", "", ""]),
])
def test_line_is_split_into_cells(line, cells):
    assert split_cells(line) == cells


def test_short_rows_get_empty_cells_and_columns_are_at_least_one_wide():
    assert printed("a", "b||c") == ["a", "-  -  -", "b     c"]


def test_bar_alone_is_a_row():
    assert printed("|") == ["", "-  -"]


def test_blank_lines_are_no_rows():
    assert printed("", "a", " \t ", "b", "") == ["a", "-", "b"]


@pytest.mark.parametrize("line", [
    "# T", "- x", "+ x", ".rule", ".table", ".foo", ".next", " .end",
    ".end x", ".set a b",
])
def test_every_other_line_is_a_row(line):
    cell = line.strip()
    assert printed(line) == [cell, "-" * len(cell)]


@pytest.mark.parametrize("end", [".end", ".end  ", ".end \t"])
def test_blanks_may_follow_the_end(end):
    assert render(f".table\na\n{end}\nb") == "a\n-\n\nb\n"


@pytest.mark.parametrize("cells, right", [
    (["1", "-2", "3.50", ""], True),
    (["", ""], False),
    ([], False),
    (["1", "a"], False),
    (["+1"], False),
    (["1."], False),
    ([".5"], False),
    (["-"], False),
    (["1,5"], False),
    (["1 000"], False),
    (["\u0661"], False),
])
def test_column_of_numbers_stands_right(cells, right):
    assert stands_right(cells) is right


def test_first_row_stands_right_with_its_column():
    assert printed("n|2024", "long name|", "x|7") == [
        "n          2024",
        "---------  ----",
        "long name",
        "x             7",
    ]


def test_first_row_does_not_count_as_a_number():
    assert printed("1", "word") == ["1", "----", "word"]


@pytest.mark.parametrize("cells, room, widths", [
    (["abcde", "abc"], 10, [5, 3]),
    (["abcde", "abc"], 9, [4, 3]),
    (["abcde", "abc"], 8, [3, 3]),
    (["abcde", "abc"], 7, [3, 2]),
    (["abcde", "abc"], 4, [1, 1]),
    (["abcde", "abc"], 3, None),
])
def test_widest_column_loses_first_and_of_several_the_rightmost(
        cells, room, widths):
    assert column_widths([cells], room) == widths


def test_cells_that_do_not_fit_are_shortened():
    assert printed("abcdefghijklmnopqrstuvwxy|z", width=20) == [
        "abcdefghijklmn...  z",
        "-----------------  -",
    ]


def test_column_is_judged_by_its_whole_cells():
    number = "1" * 30
    assert printed("a", number, width=20)[2] == "1" * 17 + "..."


def test_seven_columns_fit_in_twenty_and_eight_do_not():
    assert printed("|".join("a" * 7), width=20)[1] == "  ".join("-" * 7)
    assert error_of(table("|".join("a" * 8)), 20) == "line 1: too narrow"


def test_room_is_that_of_the_surrounding_block():
    rows = table("x" * 30)
    assert render(f".box\n{rows}\n.end", 20).splitlines()[2] == (
        "| " + "-" * 16 + " |")
    assert render(f".columns 2\n{rows}\n.end", 21).splitlines()[1] == "-" * 9
    error = error_of(".box\n" + table("|" * 6) + "\n.end", 20)
    assert error == "line 2: too narrow"


def test_too_narrow_is_reported_before_later_errors():
    text = "a\n\n" + table("|" * 30) + "\n.foo"
    assert error_of(text) == "line 3: too narrow"


@pytest.mark.parametrize("content", ["", "\n\n"])
def test_table_without_rows_prints_nothing(content):
    assert render(f"a\n.table\n{content}.end\nb") == "a\n\nb\n"


def test_table_is_one_part_that_ends_lists_and_is_not_aligned():
    text = ".align right\n+ a\n" + table("b") + "\n+ c"
    assert render(text) == "1. a\n\nb\n-\n\n1. c\n"


def test_values_are_put_into_rows():
    text = ".set a x|y\n.set e .end\n.table\n{a}\n{e}\nz"
    assert render(text) == "x  y\n-  -\n\nz\n"


@pytest.mark.parametrize("text, message", [
    (".table x", "line 1: bad argument: .table"),
    (".table\na", "line 1: not closed: .table"),
    (".box\n.table\n.end", "line 1: not closed: .box"),
    (".table\n.end\n.end", "line 3: nothing to end"),
])
def test_wrong_text_is_reported(text, message):
    assert error_of(text) == message
