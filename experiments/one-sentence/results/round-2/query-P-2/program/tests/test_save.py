"""Tests of the stage `save` and of tables that take the place of others."""

import pytest

from test_let import failed, printed
from test_main import run

PEOPLE = "table people\nname, age\nAnn, 31\nBo, 15\nCy, 40\nend\n"


def answer(*queries, tables=PEOPLE):
    return run(tables + "".join(f"{query}\n" for query in queries))


def test_example():
    result = answer(
        "from people | where age >= 18 | save adults",
        "from adults | select name",
    )
    assert result == printed("name", "Ann", "Cy")


def test_a_saving_query_prints_nothing_at_all():
    assert answer("from people | save a", "from a | save b") == ("", 0)


def test_the_saved_table_is_named_in_any_letters():
    result = answer("from people | first 1 | save One", "from ONE")
    assert result == printed("name,age", "Ann,31")


def test_saving_takes_the_place_of_the_table_that_is_read():
    result = answer("from people | first 1 | save PEOPLE", "from people")
    assert result == printed("name,age", "Ann,31")


def test_a_query_may_replace_the_table_that_it_joins():
    result = answer(
        "from people | first 1 | select name | save one",
        "from people | select name | join one on name = name | save one",
        "from people | join one on name = name",
    )
    assert result == printed("name,age", "Ann,31")


def test_a_saved_table_does_not_change_with_its_source():
    result = answer(
        "from people | save copy",
        "table people\nname\nDi\nend",
        "from copy | first 1",
        "from people",
    )
    assert result == ("name,age\nAnn,31\n\nname\nDi\n\n", 0)


def test_an_input_table_takes_the_place_of_one_above():
    result = answer(
        "from people | save t",
        "table T\na\n1\nend",
        "table People\nb\n2\nend",
        "from t",
        "from people",
    )
    assert result == ("a\n1\n\nb\n2\n\n", 0)


def test_values_are_saved_as_they_are_not_as_shown():
    result = answer(
        "from people | first 1 | let x = 1 / 3 | save t",
        "from t | let y = x * 3000 | select x, y",
    )
    assert result == printed("x,y", "0.33,1000")


def test_texts_like_numbers_and_missing_values_stay_what_they_are():
    tables = 'table t\na, b\n"1",\nend\n'
    result = answer(
        "from t | save u",
        "from u | where a = 1",
        'from u | where a = "1" and b is missing',
        tables=tables,
    )
    assert result == ('a,b\n\na,b\n1,\n\n', 0)


def test_a_table_without_rows_keeps_its_columns():
    result = answer("from people | where age > 99 | save none", "from none")
    assert result == printed("name,age")


def test_save_is_still_a_name():
    result = answer(
        "from people | rename name as save | save save",
        "from save | select save | first 1",
    )
    assert result == printed("save", "Ann")


@pytest.mark.parametrize(
    "stages",
    [
        "save",
        "save 1",
        'save "a"',
        "save from",
        "save select",
        "save table",
        "save end",
        "save a b",
        "save a, b",
        "save a |",
        "save a | first 1",
        "save a | save b",
        "Save a",
    ],
)
def test_bad_query(stages):
    result = answer(f"from nobody | {stages}")
    assert result == failed("bad query", PEOPLE)


@pytest.mark.parametrize(
    "query, message",
    [
        ("from nobody | save people", "unknown table nobody"),
        ("from people | select x | save people", "unknown column x"),
        ("from people | rename age as name | save people", "duplicate column name"),
    ],
)
def test_a_failed_query_saves_nothing(query, message):
    result = answer(query, "from people | first 1")
    out = f"error line 7: {message}\n\nname,age\nAnn,31\n\n"
    assert result == (out, 1)


def test_save_rejects_duplicate_columns_like_every_stage():
    tables = "table t\na, A\nend\n"
    result = answer("from t | save u", "from u", tables=tables)
    out = "error line 4: duplicate column A\n\nerror line 5: unknown table u\n\n"
    assert result == (out, 1)
