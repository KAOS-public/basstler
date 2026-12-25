import pytest

from test_main import run


def table(header, *rows):
    return "".join(f"{line}\n" for line in ["table t", header, *rows, "end"])


def answer(definition, stages=""):
    out, code = run(f"{definition}from t{stages}\n")
    assert code == 0
    return out


def test_example():
    cell = '"Oslo, ""old"" town"'
    assert answer(table("a", cell)) == f"a\n{cell}\n\n"


@pytest.mark.parametrize(
    "cell, printed",
    [
        ('"a,b"', '"a,b"'),
        ('" a"', '" a"'),
        ('"a "', '"a "'),
        ('" "', '" "'),
        ('""""', '""""'),
        ('","', '","'),
        ('"a b"', "a b"),
        ('"\ta\t"', "\ta\t"),
        ('"x|y"', "x|y"),
        ('"end"', "end"),
        ('"007"', "007"),
        ('"1.005"', "1.005"),
        ('""', ""),
        ('5" pipe', '"5"" pipe"'),
        ('a "b"', '"a ""b"""'),
        ('"abc', '"""abc"'),
        ('"', '""""'),
        ('"""', '""""""""'),
        ('"a" b', '"""a"" b"'),
    ],
)
def test_one_cell(cell, printed):
    assert answer(table("a", cell)) == f"a\n{printed}\n\n"


def test_quoted_cells_among_others():
    text = table("a, b, c, d", '  "x, y" \t, 5" ,"", " z "  ', ',"",",",')
    assert answer(text) == 'a,b,c,d\n"x, y","5""",," z "\n,,",",\n\n'


def test_a_quote_inside_a_plain_cell_does_not_hide_commas():
    assert answer(table("a, b", 'x", "y')) == 'a,b\n"x""","""y"\n\n'
    assert answer(table("a, b", 'x "1, 2"')) == 'a,b\n"x ""1","2"""\n\n'


def test_column_names_are_never_quoted_in_input():
    text = table('"a", 5" b', "1, 2")
    assert answer(text) == '"""a""","5"" b"\n1,2\n\n'


def test_quoted_cells_are_texts():
    text = table("a", '"12"', "100", '""')
    assert answer(text, " | sort a") == "a\n100\n12\n\n\n"
    assert answer(text, " | where a = 12") == "a\n\n"
    assert answer(text, ' | where a = "12"') == "a\n12\n\n"
    assert answer(text, " | where a is missing") == "a\n\n\n"


@pytest.mark.parametrize(
    "literal, cell",
    [
        ('"Al ""Ace"" Dee"', '"Al ""Ace"" Dee"'),
        ('"Al ""Ace"" Dee"', 'Al "Ace" Dee'),
        ('""""', '"'),
        ('""""""', '""""""'),
        ('"a|b, ""c"""', '"a|b, ""c"""'),
    ],
)
def test_quotes_in_query_texts(literal, cell):
    text = table("name", cell, "other")
    out = answer(text, f" | where name = {literal}")
    assert out.count("\n") == 3


def test_query_text_is_printed_in_quotes():
    out = answer(table("a", "1"), ' | let b = " x,""y"""')
    assert out == 'a,b\n1," x,""y"""\n\n'


@pytest.mark.parametrize("literal", ['"""', '"a""', '"a""b', '"a" "b"', '"""""'])
def test_bad_query_texts(literal):
    text = table("a", "1") + f"from t | where a = {literal}\n"
    assert run(text) == ("error line 5: bad query\n\n", 1)


@pytest.mark.parametrize("function", ["sum", "average"])
def test_errors_add_no_quotes(function):
    text = table("a, b", '1, " x, ""y"" "')
    query = f"from t | group a: {function}(b) as c\n"
    assert run(text + query) == ('error line 5: not a number:  x, "y" \n\n', 1)


def test_duplicate_column_adds_no_quotes():
    text = table('5", b', "1, 2") + "from t | let B = 1\n"
    assert run(text) == ("error line 5: duplicate column B\n\n", 1)


def test_quoted_values_group_and_join_like_plain_ones():
    text = table("a", "x", '"x"', '" x"')
    out = answer(text, " | group a: count() as n")
    assert out == 'a,n\nx,2\n" x",1\n\n'
    joined = answer(text, " | join t on a = a")
    assert joined == 'a\nx\nx\nx\nx\n" x"\n\n'
