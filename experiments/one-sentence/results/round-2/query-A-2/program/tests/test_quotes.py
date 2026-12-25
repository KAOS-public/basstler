"""Commas and double quotes in results, input tables and queries."""

import pytest

from test_main import run


def table_of(*lines, header="v"):
    return "".join(f"{line}\n" for line in ["table t", header, *lines, "end"])


def check(text, query, *printed):
    expected = "".join(f"{line}\n" for line in printed)
    assert run(text + query + "\n") == (expected + "\n", 0)


@pytest.mark.parametrize(
    "written",
    [
        '"Oslo, ""old"" town"',
        '"a,b"',
        '"say ""hi"""',
        '""""',
        '" x"',
        '"x "',
        '" "',
        '","',
    ],
)
def test_texts_that_need_quotes_print_as_written(written):
    check(table_of(written), "from t", "v", written)


@pytest.mark.parametrize(
    "written, printed",
    [
        ('"abc"', "abc"),
        ('"a b"', "a b"),
        ('""', ""),
        ('"007"', "007"),
        ('"3.50"', "3.50"),
        ('"\tx"', "\tx"),
        ('5" pipe', '"5"" pipe"'),
        ('a "b"', '"a ""b"""'),
        ('"a" b', '"""a"" b"'),
        ('"open', '"""open"'),
    ],
)
def test_cells_as_read_and_printed(written, printed):
    check(table_of(written), "from t", "v", printed)


def test_quoted_cells_may_hold_commas_among_others():
    text = table_of(' "a, b" ,"",  "c" , 5" , "d,"', header="a,b,c,d,e")
    check(text, "from t", "a,b,c,d,e", '"a, b",,c,"5""","d,"')


def test_ordinary_quotes_do_not_hide_commas():
    text = table_of('x "a,b", "y"z,w', header="a,b,c,d")
    check(text, "from t", "a,b,c,d", '"x ""a","b""","""y""z",w')


def test_empty_cells_at_the_ends():
    check(table_of(",", '"",', header="a,b"), "from t", "a,b", ",", ",")


def test_quoted_end_is_a_cell():
    check(table_of('"end"'), "from t", "v", "end")


def test_column_names_are_never_quoted_in_input():
    text = table_of("1,2", header='"a, 5" pipe"')
    check(text, "from t", '"""a","5"" pipe"""', "1,2")


@pytest.mark.parametrize(
    "condition, kept",
    [
        ("v = 12", False),
        ('v = "12"', True),
        ("v > 999", True),
        ("v is missing", False),
    ],
)
def test_quoted_numbers_are_texts(condition, kept):
    rows = ["12"] if kept else []
    check(table_of('"12"'), f"from t | where {condition}", "v", *rows)


def test_quoted_empty_cell_is_missing():
    check(table_of('""', "1"), "from t | where v is missing", "v", "")


@pytest.mark.parametrize(
    "stage, message",
    [
        ("let w = v + 1", "not a number: 12"),
        ("let w = v | let x = w + 1", "not a number: 12"),
        ('let w = "7" | let x = w + 1', "not a number: 7"),
        ("group v: sum(v) as s", "not a number: 12"),
        ("group v: max(v) as m | let x = m + 1", "not a number: 12"),
    ],
)
def test_texts_stay_texts(stage, message):
    out = run(table_of('"12"') + f"from t | {stage}\n")
    assert out == (f"error line 5: {message}\n\n", 1)


def test_quoted_and_plain_numbers_differ_in_groups_and_joins():
    text = table_of('"1"', "1")
    check(text, "from t | group v: count() as n", "v,n", "1,1", "1,1")
    other = 'table u\nk,w\n1,number\n"1",text\nend\n'
    check(text + other, "from t | join u on v = k", "v,w", "1,text", "1,number")


@pytest.mark.parametrize(
    "literal, printed",
    [
        ('"Al ""Ace"" Dee"', '"Al ""Ace"" Dee"'),
        ('""""', '""""'),
        ('"a,b"', '"a,b"'),
        ('" a "', '" a "'),
        ('"007"', "007"),
    ],
)
def test_query_texts(literal, printed):
    text = table_of("x")
    check(text, f"from t | let w = {literal} | select w", "w", printed)


def test_query_text_with_quotes_finds_its_cell():
    text = table_of('Al "Ace" Dee', "Bo")
    query = 'from t | where v = "Al ""Ace"" Dee"'
    check(text, query, "v", '"Al ""Ace"" Dee"')


@pytest.mark.parametrize("literal", ['"', '"""', '"a""', '"a"b"', '"a" "b"'])
def test_bad_query_texts(literal):
    out = run(table_of() + f"from t | where v = {literal}\n")
    assert out == ("error line 4: bad query\n\n", 1)


def test_errors_never_add_quotes():
    out = run(table_of('"a, ""b"""') + "from t | let w = v + 1\n")
    assert out == ('error line 5: not a number: a, "b"\n\n', 1)
    text = table_of("1,2", header='a",b')
    out = run(text + "from t | let c = 1 | rename b as c\n")
    assert out == ("error line 5: duplicate column c\n\n", 1)
