import pytest

from test_main import run

PEOPLE = """table people
name, age, city
Ann, 31, Rome
Bo, 25, Oslo
Cy, 40, Rome
Di, 25, Rome
end
"""

ANN, BO, CY, DI = "Ann,31,Rome", "Bo,25,Oslo", "Cy,40,Rome", "Di,25,Rome"


def check(stages, rows, header="name,age,city", table=PEOPLE):
    printed = "".join(f"{line}\n" for line in [header, *rows])
    assert run(table + f"from people | {stages}\n") == (printed + "\n", 0)


@pytest.mark.parametrize(
    "stages, rows",
    [
        ("sort age", [BO, DI, ANN, CY]),
        ("sort age desc", [CY, ANN, BO, DI]),
        ("sort city", [BO, ANN, CY, DI]),
        ("sort city desc", [ANN, CY, DI, BO]),
        ("sort city desc, age", [DI, ANN, CY, BO]),
        ("sort city, age desc", [BO, CY, ANN, DI]),
        ("sort age, name desc", [DI, BO, ANN, CY]),
        ("sort CITY desc , Age", [DI, ANN, CY, BO]),
        ("sort age, AGE desc", [BO, DI, ANN, CY]),
        ("sort age desc, age", [CY, ANN, BO, DI]),
        ("sort city, age, city desc", [BO, DI, ANN, CY]),
        ("sort name desc | sort age", [DI, BO, ANN, CY]),
        ('sort age | where city = "Rome"', [DI, ANN, CY]),
    ],
)
def test_sort(stages, rows):
    check(stages, rows)


def test_sort_after_select():
    check("select name | sort name desc", ["Di", "Cy", "Bo", "Ann"], "name")


MIXED = """table people
v, n
b, 1
10, 2
, 3
B, 4
9, 5
-1.5, 6
a, 7
, 8
9.0, 9
end
"""


@pytest.mark.parametrize(
    "stages, numbers",
    [
        ("sort v", "6 5 9 2 4 7 1 3 8"),
        ("sort v desc", "1 7 4 2 5 9 6 3 8"),
        ("sort v, n desc", "6 9 5 2 4 7 1 8 3"),
        ("sort v desc, n desc", "1 7 4 2 9 5 6 8 3"),
    ],
)
def test_numbers_texts_and_missing_values(stages, numbers):
    check(f"{stages} | select n", numbers.split(), "n", MIXED)


def test_table_without_rows():
    check("sort a desc", [], "a", "table people\na\nend\n")


def test_desc_may_be_a_column_name():
    table = "table people\ndesc\n1\n2\nend\n"
    check("sort desc", ["1", "2"], "desc", table)
    check("sort desc desc", ["2", "1"], "desc", table)


@pytest.mark.parametrize(
    "stage",
    [
        "sort",
        "sort desc desc desc",
        "sort age,",
        "sort , age",
        "sort age city",
        "sort age asc",
        "sort age DESC",
        "sort age desc desc",
        "sort 1",
        'sort "age"',
        "sort from",
        "Sort age",
        "sort nope,",
    ],
)
def test_bad_sort(stage):
    out = run(PEOPLE + f"from people | {stage}\n")
    assert out == ("error line 8: bad query\n\n", 1)


@pytest.mark.parametrize("stage", ["sort Nope", "sort age, Nope desc, NOPE"])
def test_unknown_column(stage):
    out = run(PEOPLE + f"from people | {stage}\n")
    assert out == ("error line 8: unknown column Nope\n\n", 1)
