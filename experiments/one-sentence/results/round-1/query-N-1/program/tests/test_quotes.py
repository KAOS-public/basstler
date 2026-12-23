import pytest

from test_main import run


def ask(rows, query="from t", columns="a"):
    lines = ["table t", columns, *rows, "end", query]
    return run("\n".join(lines) + "\n")


def printed(*lines):
    return "".join(line + "\n" for line in [*lines, ""]), 0


def test_quoted_cell_with_commas_and_quotes_comes_out_as_written():
    cell = '"Oslo, ""old"" town"'
    assert ask([cell]) == printed("a", cell)


def test_quoted_cells_between_other_cells():
    rows = ['1 , "x,y" ,2', '"p","",', ', ,"q,"']
    out = printed("a,b,c", '1,"x,y",2', "p,,", ',,"q,"')
    assert ask(rows, columns="a,b,c") == out


@pytest.mark.parametrize(
    "cell, shown",
    [
        ('"plain"', "plain"),
        ('" x"', '" x"'),
        ('"x "', '"x "'),
        ('"  "', '"  "'),
        ('""""', '""""'),
        ('"a|b"', "a|b"),
        ('5" pipe', '"5"" pipe"'),
        ('say "hi"', '"say ""hi"""'),
        ('x""', '"x"""""'),
        ('"end"', "end"),
    ],
)
def test_how_a_cell_is_read_and_shown(cell, shown):
    assert ask([cell]) == printed("a", shown)


def test_quote_inside_an_unquoted_cell_does_not_protect_a_comma():
    assert ask(['5" pipe, 6"'], columns="a,b") == printed("a,b", '"5"" pipe","6"""')


def test_empty_quotes_are_a_missing_value():
    query = "from t | where a is missing"
    assert ask(['""', "1"], query) == printed("a", "")


def test_quoted_number_is_a_text():
    rows = ['"12"', "12", '"007"']
    assert ask(rows, 'from t | where a = "12"') == printed("a", "12")
    assert ask(rows, "from t | where a = 12") == printed("a", "12")
    assert ask(rows, "from t | sort a") == printed("a", "12", "007", "12")


def test_sum_of_a_quoted_number_is_an_error():
    out = ("error line 5: not a number: 12\n\n", 1)
    assert ask(['"12"'], "from t | group a: sum(a) as s") == out


def test_error_lines_add_no_quotes():
    out = ('error line 5: not a number: Oslo, "old" \n\n', 1)
    assert ask(['"Oslo, ""old"" "'], "from t | let b = a + 1") == out


@pytest.mark.parametrize(
    "literal, cell",
    [
        ('"Al ""Ace"" Dee"', '"Al ""Ace"" Dee"'),
        ('"Al ""Ace"" Dee"', 'Al "Ace" Dee'),
        ('""""', '""""'),
        ('"a "" | b"', '"a "" | b"'),
    ],
)
def test_query_text_with_double_quotes(literal, cell):
    query = f"from t | where a = {literal} | group a: count() as n"
    # Each of these literals is also how its text is shown.
    assert ask([cell, "other"], query) == printed("a,n", f"{literal},1")


def test_let_with_quotes_in_a_text():
    out = printed("a,b", '1,"say ""hi"", Bo"')
    assert ask(["1"], 'from t | let b = "say ""hi"", Bo"') == out


@pytest.mark.parametrize("literal", ['"', '"""', '"a""', '"a"b"', '"" ""'])
def test_badly_quoted_query_text(literal):
    out = ("error line 5: bad query\n\n", 1)
    assert ask(["1"], f"from t | where a = {literal}") == out


def test_long_quoted_text():
    cell = '"' + 'a,""' * 100_000 + '"'
    assert ask([cell]) == printed("a", cell)
