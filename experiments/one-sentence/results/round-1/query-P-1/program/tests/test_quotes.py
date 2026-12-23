import pytest
from test_main import run
from test_shown import answer


def test_example_of_the_requirement():
    text = '"Oslo, ""old"" town"'
    assert answer(f"a\n{text}\n") == f"a\n{text}\n\n"


@pytest.mark.parametrize(
    "written, shown",
    [
        ('"a,b"', '"a,b"'),
        ('" a"', '" a"'),
        ('"a "', '"a "'),
        ('" "', '" "'),
        ('""""', '""""'),
        ('"a b"', "a b"),
        ('"\ta\t"', "\ta\t"),
        ('"end"', "end"),
        ('"007"', "007"),
        ('5" pipe', '"5"" pipe"'),
        ('a "b"', '"a ""b"""'),
    ],
)
def test_cell_is_printed(written, shown):
    assert answer(f"v\n{written}\n") == f"v\n{shown}\n\n"


def test_quoted_cells_among_others():
    table = 'a, b, c\n  "x, y"  ,"", " z " \n,"p""",q\n'
    assert answer(table) == 'a,b,c\n"x, y",," z "\n,"p""",q\n\n'


@pytest.mark.parametrize(
    "written, shown",
    [
        ('"a, b', '"""a",b'),
        ('"a"b, c', '"""a""b",c'),
        ('"a"", b', '"""a""""",b'),
    ],
)
def test_quote_without_proper_end_is_ordinary(written, shown):
    assert answer(f"x, y\n{written}\n") == f"x,y\n{shown}\n\n"


def test_column_names_are_never_read_as_quoted():
    assert answer('"a, b", 5"\n') == '"""a","b""","5"""\n\n'


def test_quoted_number_is_a_text():
    table = 'v\n"12"\n12\n'
    assert answer(table, "from t | where v = 12") == "v\n12\n\n"
    assert answer(table, 'from t | where v = "12"') == "v\n12\n\n"
    assert answer(table, "from t | sort v desc | where v > 100") == "v\n12\n\n"


def test_quoted_empty_cell_is_missing():
    table = 'a, b\n"", 1\n'
    assert answer(table, "from t | where a is missing") == "a,b\n,1\n\n"


@pytest.mark.parametrize(
    "literal, cell",
    [
        ('"Al ""Ace"" Dee"', 'Al "Ace" Dee'),
        ('""""', '"""" '),
        ('"a,""|"', '"a,""|"'),
    ],
)
def test_quotes_in_query_texts(literal, cell):
    query = f"from t | where name = {literal} | group name: count() as n"
    out = answer(f"name\n{cell}\nother\n", query)
    assert out.endswith(",1\n\n")


def test_let_with_quoted_text():
    query = 'from t | let b = " ""x"", "'
    assert answer("a\n1\n", query) == 'a,b\n1," ""x"", "\n\n'


@pytest.mark.parametrize("literal", ['"', '"""', '"a""', '"a" "b"'])
def test_unfinished_query_text(literal):
    out, code = run(f"table t\na\nend\nfrom t | where a = {literal}\n")
    assert (out, code) == ("error line 4: bad query\n\n", 1)


@pytest.mark.parametrize(
    "table, query, message",
    [
        ('a\n"x, ""y"""\n', "from t | let b = a + 1", 'not a number: x, "y"'),
        ('a", a"\n', "from t | select x", "unknown column x"),
    ],
)
def test_errors_add_no_quotes(table, query, message):
    out, code = run(f"table t\n{table}end\n{query}\n")
    assert code == 1
    assert out.startswith("error line ")
    assert out.endswith(f": {message}\n\n")


def test_duplicate_column_error_adds_no_quotes():
    tables = "".join(f'table {name}\nk, a"\nend\n' for name in "tu")
    text = f"{tables}from t | join u on k = k\n"
    assert run(text) == ('error line 7: duplicate column a"\n\n', 1)
