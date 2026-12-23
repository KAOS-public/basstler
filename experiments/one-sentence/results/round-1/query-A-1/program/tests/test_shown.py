"""Numbers are rounded for showing only."""
import pytest

from test_main import run


def assert_answer(cells, stages, expected):
    rows = "".join(f"{cell},x\n" for cell in cells)
    text = f"table t\nv, w\n{rows}end\nfrom t{stages} | select v\n"
    assert run(text) == (0, "\n".join(["v", *expected]) + "\n\n")


@pytest.mark.parametrize(
    "cell, expected",
    [
        ("3.50", "3.5"),
        ("1.005", "1.01"),
        ("-1.005", "-1.01"),
        ("007", "7"),
        ("12.00", "12"),
        ("-0.001", "0"),
        ("-0", "0"),
        ("0.005", "0.01"),
        ("-0.005", "-0.01"),
        ("0.125", "0.13"),
        ("1.00499999999999999999999999999999999", "1"),
        ("9.995", "10"),
        ("-007.10", "-7.1"),
        ("100", "100"),
        ("123456789012345678901234567890.125", "123456789012345678901234567890.13"),
        ("1" + "0" * 50, "1" + "0" * 50),
    ],
)
def test_numbers(cell, expected):
    assert_answer([cell], "", [expected])


@pytest.mark.parametrize("cell", ["+1.500", ".500", "1.", "1.500e3", "007a"])
def test_text_is_not_rounded(cell):
    assert_answer([cell], "", [cell])


@pytest.mark.parametrize(
    "stages, expected",
    [
        (" | where v = 1.001", ["1"]),
        (" | where v > 1.001", ["1"]),
        (" | where v = 1", []),
        (" | sort v", ["1", "1"]),
        (" | select v, w | where v != 1.002", ["1"]),
    ],
)
def test_later_stages_use_exact_values(stages, expected):
    assert_answer(["1.002", "1.001"], stages, expected)


def test_sort_uses_exact_values():
    text = "table t\nv, id\n1.002, a\n1.001, b\nend\nfrom t | sort v\n"
    assert run(text) == (0, "v,id\n1,b\n1,a\n\n")


def test_every_column_of_every_row_is_rounded():
    text = "table t\na, b\n1.239, 02\n, -4.0\nend\nfrom t\n"
    assert run(text) == (0, "a,b\n1.24,2\n,-4\n\n")
