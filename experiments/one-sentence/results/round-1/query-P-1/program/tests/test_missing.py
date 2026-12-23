import pytest
from test_main import run

PEOPLE = "table people\nname, age, city\nAnn, 31, Rome\nCy, , Oslo\n, 25,\nend\n"
ANN = "Ann,31,Rome"
CY = "Cy,,Oslo"
NAMELESS = ",25,"


def answer(query):
    out, code = run(f"{PEOPLE}{query}\n")
    assert code == 0
    return out


def rows(*lines):
    return "".join(f"{line}\n" for line in ("name,age,city", *lines)) + "\n"


def test_missing_values_print_as_nothing():
    assert answer("from people") == rows(ANN, CY, NAMELESS)


def test_single_missing_column_prints_empty_lines():
    assert answer("from people | select age") == "age\n31\n\n25\n\n"


def test_line_of_commas_is_a_row_of_missing_values():
    assert run("table t\na, b\n\n,\n \nend\nfrom t\n") == ("a,b\n,\n\n", 0)


@pytest.mark.parametrize("sign", ["=", "!=", "<", "<=", ">", ">="])
@pytest.mark.parametrize(
    "left, right",
    [
        ("age", "31"),
        ("31", "age"),
        ("age", "age"),
        ("age", '"a"'),
        ('""', "name"),
        ('""', '""'),
    ],
)
def test_comparison_with_missing_is_false(sign, left, right):
    query = f'from people | where name = "Cy" | where {left} {sign} {right}'
    assert answer(query) == rows()


def test_not_equal_leaves_missing_out():
    assert answer("from people | where age != 31") == rows(NAMELESS)


@pytest.mark.parametrize(
    "condition, expected",
    [
        ("age is missing", [CY]),
        ("age is not missing", [ANN, NAMELESS]),
        ("name is missing", [NAMELESS]),
        ('"" is missing', [ANN, CY, NAMELESS]),
        ('"" is not missing', []),
        ('"x" is missing', []),
        ("0 is not missing", [ANN, CY, NAMELESS]),
    ],
)
def test_missing_tests(condition, expected):
    assert answer(f"from people | where {condition}") == rows(*expected)


@pytest.mark.parametrize("word", ["is", "not", "missing"])
def test_words_of_the_test_can_name_columns(word):
    text = f"table t\n{word}, b\n, 1\n2, 3\nend\n"
    query = f"from t | where {word} is not missing | where {word} = 2\n"
    assert run(text + query) == (f"{word},b\n2,3\n\n", 0)


@pytest.mark.parametrize("condition", ["x is missing", "x is not missing"])
def test_unknown_column_in_missing_test(condition):
    out, code = run(f"table t\na\nend\nfrom t | where {condition}\n")
    assert (out, code) == ("error line 4: unknown column x\n\n", 1)
