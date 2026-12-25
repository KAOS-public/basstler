import pytest

from test_let import failed, printed
from test_main import run

SALES = (
    "table sales\nshop, quarter, amount\n"
    "north, Q2, 5\n"
    "south, Q1, 7\n"
    "north, Q1, 1\n"
    "north, Q2, 2\n"
    "east, , 100\n"
    "end\n"
)


def answer(stages, table=SALES):
    return run(f"{table}from {table.split()[1]} | {stages}\n")


def table_of(header, *rows):
    return f"table t\n{header}\n" + "".join(f"{row}\n" for row in rows) + "end\n"


@pytest.mark.parametrize(
    "calculation, north, south",
    [
        ("sum(amount)", "north,1,7", "south,7,"),
        ("average(amount)", "north,1,3.5", "south,7,"),
        ("min(amount)", "north,1,2", "south,7,"),
        ("max(amount)", "north,1,5", "south,7,"),
    ],
)
def test_calculations(calculation, north, south):
    out = printed("shop,Q1,Q2", north, south)
    assert answer(f"pivot quarter: {calculation}") == out


def test_count_keeps_the_other_columns_and_leaves_cells_missing():
    assert answer("pivot QUARTER: count()") == printed(
        "shop,amount,Q1,Q2",
        "north,5,,1",
        "south,7,1,",
        "north,1,1,",
        "north,2,,1",
    )


def test_missing_results_and_missing_kept_values():
    table = table_of("g, k, x", ", a, 1", "1, a, ", ", b, 2", "1, a, 3")
    assert answer("pivot k: sum(x)", table) == printed("g,a,b", ",1,2", "1,,")


def test_no_columns_stay():
    table = table_of("k, x", "b, 1", "a, 2", "b, 3")
    assert answer("pivot k: sum(x)", table) == printed("a,b", "2,4")
    assert answer("pivot k: count()", table_of("k", "a", "a")) == printed("a", "2")


@pytest.mark.parametrize("rows", [[], [", 1"]])
def test_no_rows_remain(rows):
    table = table_of("k, x", *rows)
    assert answer("pivot k: sum(x)", table) == printed("")
    table = table_of("g, k", *[", "] * len(rows))
    assert answer("pivot k: count()", table) == printed("g")


def test_the_column_may_also_be_calculated():
    table = table_of("g, x", "1, 2", "1, 2", "1, 3")
    assert answer("pivot x: sum(X)", table) == printed("g,2,3", "1,4,3")


def test_order_and_names_of_new_columns():
    cells = ["b", "10", "B2", "-1.5", "9.994", '"1.50"', '"007"', '"a,b"']
    assert answer("pivot k: count()", table_of("k", *cells)) == printed(
        '-1.5,9.99,10,007,1.50,B2,"a,b",b', "1,1,1,1,1,1,1,1"
    )


def test_texts_like_numbers_keep_their_form_in_later_queries():
    table = table_of("k", '"1.50"', '"007"')
    queries = "from t | pivot k: count() | save u\nfrom u\n"
    assert run(table + queries) == printed("007,1.50", "1,1")


@pytest.mark.parametrize(
    "rows, name",
    [
        (["a, 1", "A, 1"], "a"),
        (["1.001, 1", "1.002, 1"], "1"),
        (['"1", 1', "1, 1"], "1"),
        (["G, 1"], "G"),
    ],
)
def test_duplicate_columns(rows, name):
    table = table_of("k, g", *rows)
    assert answer("pivot k: count()", table) == failed(f"duplicate column {name}", table)


def test_later_stages_use_the_new_columns():
    stages = "pivot quarter: sum(amount) | where q1 > 1 | select Q1, shop"
    assert answer(stages) == printed("Q1,shop", "7,south")


@pytest.mark.parametrize(
    "stage, message",
    [
        ("pivot x: sum(y)", "unknown column x"),
        ("pivot quarter: sum(y)", "unknown column y"),
        ("pivot quarter: max(shop) | select quarter", "unknown column quarter"),
        ("pivot quarter: sum(shop)", "not a number: north"),
    ],
)
def test_wrong_names_and_values(stage, message):
    assert answer(stage) == failed(message, SALES)


def test_dropped_rows_are_not_read():
    table = table_of("k, x", ", text", "a, 1")
    assert answer("pivot k: sum(x)", table) == printed("a", "1")


@pytest.mark.parametrize(
    "malformed",
    [
        "pivot",
        "pivot quarter",
        "pivot quarter:",
        "pivot quarter sum(amount)",
        "pivot : count()",
        "pivot shop, quarter: count()",
        "pivot quarter: count(amount)",
        "pivot quarter: sum()",
        "pivot quarter: sum(amount) as s",
        "pivot quarter: count(), count()",
        "pivot quarter: median(amount)",
    ],
)
def test_bad_query(malformed):
    assert answer(malformed) == failed("bad query", SALES)
