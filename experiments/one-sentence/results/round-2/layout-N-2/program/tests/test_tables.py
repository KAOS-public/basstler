import pytest

from test_boxes import box, narrow
from test_render import rendered


def table(*rows):
    return "\n".join([".table", *rows, ".end"])


def printed(*lines):
    return "".join(line + "\n" for line in lines)


def test_example():
    text = table("Item | Price", "Tea | 2.50")
    assert rendered(text) == printed("Item  Price", "----  -----",
                                     "Tea    2.50")


def test_cells_are_trimmed_and_padded():
    text = table("  a \t  b  |c", "", " \t ", "d")
    assert rendered(text) == printed("a b  c", "---  -", "d")


def test_bar_alone_is_a_row():
    assert rendered(table("|")) == printed("", "-  -")
    assert rendered(table("|a|")) == printed("   a", "-  -  -")


def test_rows_have_no_meaning():
    lines = ["# h", ".end x", " .end", ".table", ".box", ".foo"]
    assert rendered(table(*lines)) == printed(
        "# h", "------", ".end x", ".end", ".table", ".box", ".foo")


def test_values_are_put_in():
    text = ".set v x|y\n" + table("{v}")
    assert rendered(text) == printed("x  y", "-  -")


def test_value_may_end_the_table():
    assert rendered(".set e .end\n.table\na\n{e}\nb") == "a\n-\n\nb\n"


@pytest.mark.parametrize("cells", [
    ["1", "-2", "3.5", ""], ["0"],
])
def test_number_column_stands_right(cells):
    rows = ["head|x", *(f"{cell}|x" for cell in cells)]
    assert rendered(table(*rows)).startswith("head  x\n")
    assert rendered(table(*rows)).splitlines()[2] == f"{cells[0]:>4}  x"


@pytest.mark.parametrize("cell", ["+1", "1.", ".5", "1,5", "--1", "-", "a", ""])
def test_other_column_stands_left(cell):
    lines = rendered(table("head|x", f"{cell}|x", "|x")).splitlines()
    assert lines[2] == f"{cell:<4}  x"


def test_first_row_does_not_decide():
    assert rendered(table("1", "abc")) == printed("1", "---", "abc")
    assert rendered(table("a", "100")) == printed("  a", "---", "100")


def test_widest_column_shrinks_rightmost_first():
    text = table("a" * 12 + "|" + "b" * 12)
    assert narrow(text).stdout == printed(
        "a" * 6 + "...  " + "b" * 6 + "...", "-" * 9 + "  " + "-" * 9)
    text = table("a" * 30 + "|" + "b" * 3)
    assert narrow(text).stdout == printed(
        "a" * 12 + "...  bbb", "-" * 15 + "  ---")
    text = table("a" * 10 + "|" + "b" * 9)
    assert narrow(text).stdout.splitlines()[1] == "-" * 9 + "  " + "-" * 9


def test_columns_shrink_down_to_one():
    text = table("|".join(["ab"] * 7))
    assert narrow(text).stdout == printed(
        "ab  .  .  .  .  .  .", "--  -  -  -  -  -  -")


@pytest.mark.parametrize("text", ["", "\n \t"])
def test_without_rows_nothing_is_printed(text):
    assert rendered(f"a\n.table\n{text}\n.end\nb") == "a\n\nb\n"


def test_in_a_box_and_alignment_does_not_apply():
    text = ".align right\n.box\n" + table("a|1") + "\n.end"
    assert narrow(text).stdout == box("a  1", "-  -")


@pytest.mark.parametrize("text, error", [
    (".table x\n.foo", "line 1: bad argument: .table"),
    ("a\n.table\n.foo", "line 2: not closed: .table"),
    (table("|" * 7) + "\n.foo", "line 1: too narrow"),
    ("a\n\n" + table("|" * 7), "line 3: too narrow"),
    (".table\n" + "|" * 7, "line 1: not closed: .table"),
    (".box\n" * 3 + table("a|b|c|d"), "line 4: too narrow"),
    (table() + "\n.end", "line 3: nothing to end"),
])
def test_wrong_table(text, error):
    result = narrow(text)
    assert result.returncode == 1
    assert result.stdout == error + "\n"
