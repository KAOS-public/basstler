"""The `save` stage: keeping the result of a query as a table."""
import pytest

from test_main import PEOPLE, assert_error, run

QUERY_LINE = len(PEOPLE.splitlines()) + 1


def assert_output(queries, *answers, code=0, tables=PEOPLE):
    """Each answer is the lines of one printed block."""
    expected = "".join("\n".join(answer) + "\n\n" for answer in answers)
    assert run(tables + "".join(f"{q}\n" for q in queries)) == (code, expected)


def test_example():
    assert_output(
        ["from people | where age >= 30 | save adults", "from adults | select name"],
        ["name", "Ann"],
    )


def test_saving_prints_nothing():
    assert run(PEOPLE + "from people | save copy\n") == (0, "")


def test_saved_table_is_used_like_any_other():
    assert_output(
        [
            "from people | select name | rename name as who | save Others",
            "from people | join OTHERS on name = who",
        ],
        ["name,age", "Ann,31", "Bo,25"],
    )


def test_saved_table_takes_the_place_of_its_own_source():
    assert_output(
        ["from people | first 1 | save PEOPLE", "from people"],
        ["name,age", "Ann,31"],
    )


def test_saved_table_may_join_the_one_it_replaces():
    tables = "table a\nk\n1\nend\ntable b\nj, v\n1, x\nend\n"
    assert_output(
        ["from a | join b on k = j | save b", "from b"],
        ["k,v", "1,x"],
        tables=tables,
    )


def test_saved_table_stays_when_its_source_is_replaced():
    assert_output(
        [
            "from people | save copy",
            "table people\nname\nCy\nend",
            "from copy",
            "from people",
        ],
        ["name,age", "Ann,31", "Bo,25"],
        ["name", "Cy"],
    )


def test_input_table_takes_the_place_of_a_saved_one():
    assert_output(
        ["from people | save t", "table T\nx\n1\nend", "from t"],
        ["x", "1"],
    )


def test_values_are_kept_unrounded():
    assert_output(
        [
            "from people | let third = age / 3 | save thirds",
            "from thirds | let back = third * 3 | select back",
        ],
        ["back", "31", "25"],
    )


def test_table_without_rows_keeps_its_columns():
    assert_output(
        ["from people | where age > 99 | save none", "from none"],
        ["name,age"],
    )


def test_columns_of_one_name_are_saved_as_they_are():
    tables = "table t\nv, V\n1, 2\nend\n"
    assert_output(
        ["from t | save u", "from u"], ["v,V", "1,2"], tables=tables
    )


def test_failing_query_saves_nothing():
    assert_output(
        ["from people | select x | save people", "from people | save t | pick",
         "from people", "from t"],
        [f"error line {QUERY_LINE}: unknown column x"],
        [f"error line {QUERY_LINE + 1}: bad query"],
        ["name,age", "Ann,31", "Bo,25"],
        [f"error line {QUERY_LINE + 3}: unknown table t"],
        code=1,
    )


@pytest.mark.parametrize(
    "query",
    [
        "save t",
        "from people save t",
        "from people | save",
        "from people | save 1t",
        "from people | save from",
        'from people | save "t"',
        "from people | save t u",
        "from people | save t |",
        "from people | save t | select name",
        "from people | save t | save u",
        "from people | Save t",
        "from pets | save t | where age > 1",
    ],
)
def test_bad_save(query):
    assert_error(query, "bad query")


def test_save_is_still_a_column_name():
    tables = "table t\nsave\n1\nend\n"
    assert_output(
        ["from t | select save | save save", "from save"],
        ["save", "1"],
        tables=tables,
    )
