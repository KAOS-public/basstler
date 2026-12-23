import pytest
from test_main import run

PEOPLE = (
    "table people\nName, age, city\n"
    "Ann, 31, Rome\nBo, 25, Oslo\nCy, 40, Rome\nDi, 19, Oslo\nend\n"
)


def column(cells, stages):
    """Returns the cells of the one column `v` after the stages."""
    table = "table t\nv\n" + "".join(f"{cell}\n" for cell in cells) + "end\n"
    out, code = run(f"{table}from t | {stages}\n")
    assert code == 0
    return out.split("\n")[1:-2]


def names(stages):
    out, code = run(f"{PEOPLE}from people | {stages} | select name\n")
    assert code == 0
    return out.split()[1:]


def test_sort_example():
    out, code = run(f"{PEOPLE}from people | sort city desc, age\n")
    assert out == (
        "Name,age,city\nAnn,31,Rome\nCy,40,Rome\nDi,19,Oslo\nBo,25,Oslo\n\n"
    )
    assert code == 0


@pytest.mark.parametrize(
    "stages, names_in_order",
    [
        ("sort age", "Di Bo Ann Cy"),
        ("sort AGE desc", "Cy Ann Bo Di"),
        ("sort city", "Bo Di Ann Cy"),
        ("sort city desc", "Ann Cy Bo Di"),
        ("sort city, age desc", "Bo Di Cy Ann"),
        ("sort city desc, age desc", "Cy Ann Bo Di"),
        ("sort city, CITY desc", "Bo Di Ann Cy"),
        ("sort city desc, City", "Ann Cy Bo Di"),
        ("sort city, City desc, age", "Di Bo Ann Cy"),
        ("sort age | sort city", "Di Bo Ann Cy"),
        ("sort age | where age > 20", "Bo Ann Cy"),
    ],
)
def test_sort_order(stages, names_in_order):
    assert names(stages) == names_in_order.split()


@pytest.mark.parametrize(
    "stages, by_value",
    [
        ("sort v", ["-2", "9", "10", "B", "a", "ab", "é"]),
        ("sort v desc", ["é", "ab", "a", "B", "10", "9", "-2"]),
    ],
)
def test_values_are_ordered_as_less_than_orders_them(stages, by_value):
    assert column(["a", "10", "é", "-2", "ab", "9", "B"], stages) == by_value


@pytest.mark.parametrize(
    "stages, with_ties",
    [
        ("sort v", "b c e a d"),
        ("sort v desc", "a d b c e"),
    ],
)
def test_equal_rows_keep_their_order(stages, with_ties):
    table = "table t\nv, w\n2, a\n1.0, b\n1, c\n2.0, d\n01, e\nend\n"
    out, code = run(f"{table}from t | {stages} | select w\n")
    assert (out.split()[1:], code) == (with_ties.split(), 0)


@pytest.mark.parametrize(
    "stages, with_missing",
    [
        ("sort v", ["1,c", "2,a", ",b", ",d"]),
        ("sort v desc", ["2,a", "1,c", ",b", ",d"]),
        ("sort v, w desc", ["1,c", "2,a", ",d", ",b"]),
    ],
)
def test_missing_values_come_last(stages, with_missing):
    table = "table t\nv, w\n2, a\n, b\n1, c\n, d\nend\n"
    out, code = run(f"{table}from t | {stages}\n")
    assert (out.split()[1:], code) == (with_missing, 0)


@pytest.mark.parametrize("word", ["desc", "sort"])
def test_words_of_sorting_can_name_columns(word):
    text = f"table t\n{word}\n1\n2\nend\nfrom t | sort {word} desc\n"
    assert run(text) == (f"{word}\n2\n1\n\n", 0)


@pytest.mark.parametrize(
    "stage",
    [
        "sort",
        "Sort age",
        "sort age,",
        "sort ,age",
        "sort age city",
        "sort age DESC",
        "sort age asc",
        "sort age desc desc",
        "sort age desc city",
        "sort age, desc desc desc",
        "sort 1",
        'sort "age"',
        "sort from",
        "sort nothing |",
    ],
)
def test_bad_sort(stage):
    out, code = run(f"{PEOPLE}from people | {stage}\n")
    assert (out, code) == ("error line 8: bad query\n\n", 1)


@pytest.mark.parametrize(
    "stages, name",
    [
        ("sort Xy, z", "Xy"),
        ("sort age, z desc", "z"),
        ("select name | sort age", "age"),
    ],
)
def test_unknown_sort_column(stages, name):
    out, code = run(f"table t\nname, age\nend\nfrom t | {stages}\n")
    assert (out, code) == (f"error line 4: unknown column {name}\n\n", 1)
