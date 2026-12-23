"""Commas and double quotes in texts."""
import pytest

from test_main import run


def table(header, *rows):
    return "\n".join(["table t", header, *rows, "end", ""])


def assert_answer(rows, query, *lines, header="v"):
    text = table(header, *rows) + query + "\n"
    assert run(text) == (0, "\n".join(lines) + "\n\n")


def test_example():
    cell = '"Oslo, ""old"" town"'
    assert_answer([cell], "from t", "v", cell)


@pytest.mark.parametrize(
    "cell, printed",
    [
        ('"a,b"', '"a,b"'),
        ('" a"', '" a"'),
        ('"a "', '"a "'),
        ('" "', '" "'),
        ('""""', '""""'),
        ('","', '","'),
        ('"plain"', "plain"),
        ('"a  b"', "a  b"),
        ('"\ta"', "\ta"),
        ('"end"', "end"),
        ('""', ""),
        ('5" pipe', '"5"" pipe"'),
        ('a ""b""', '"a """"b"""""'),
        ('a"', '"a"""'),
    ],
)
def test_cells(cell, printed):
    assert_answer([cell], "from t", "v", printed)


def test_quoted_cells_at_every_place():
    row = '  "a,1" , b ,"", "c" ,  "d,"  '
    assert_answer([row], "from t", "a,b,c,d,e", '"a,1",b,,c,"d,"', header="a,b,c,d,e")


def test_plain_cell_with_quote_ends_at_the_comma():
    assert_answer(['5" pipe, x"'], "from t", "a,b", '"5"" pipe","x"""', header="a,b")


@pytest.mark.parametrize(
    "row, printed",
    [
        ('"a, b', '"""a",b'),
        ('"a" x, b', '"""a"" x",b'),
    ],
)
def test_quote_that_does_not_enclose_the_cell_is_ordinary(row, printed):
    assert_answer([row], "from t", "a,b", printed, header="a,b")


def test_column_names_are_read_as_written_and_printed_quoted():
    assert_answer(["1,2"], "from t", '"""a""","5"""', "1,2", header='"a", 5"')


def test_quoted_number_is_a_text():
    rows = ['"12"', "12", '"007"']
    assert_answer(rows, "from t | where v = 12", "v", "12")
    assert_answer(rows, 'from t | where v = "12"', "v", "12")
    assert_answer(rows, "from t | sort v", "v", "12", "007", "12")


def test_empty_quotes_are_a_missing_value():
    assert_answer(['""', "a"], "from t | where v is missing", "v", "")


def test_error_lines_add_no_quotes():
    text = table("v", '" 1, ""2"" "') + "from t | let w = v + 1\n"
    assert run(text) == (1, 'error line 5: not a number:  1, "2" \n\n')


@pytest.mark.parametrize(
    "literal, printed",
    [
        ('"Al ""Ace"" Dee"', '"Al ""Ace"" Dee"'),
        ('""""', '""""'),
        ('""""""', '""""""'),
        ('"a | b, c"', '"a | b, c"'),
    ],
)
def test_quotes_in_query_texts(literal, printed):
    query = f"from t | where v = {literal}"
    assert_answer([printed, "other"], query, "v", printed)


def test_texts_from_queries_and_groups_are_quoted_in_results():
    query = 'from t | let w = " x" | group w: count() as n, max(v) as m'
    assert_answer(['"a,b"'], query, "w,n,m", '" x",1,"a,b"')


@pytest.mark.parametrize("literal", ['"', '"""', '"a""', '"a""b', '"a" "b"'])
def test_unclosed_query_text_is_bad(literal):
    text = table("v", "a") + f"from t | where v = {literal}\n"
    assert run(text) == (1, "error line 5: bad query\n\n")
