import pytest

from test_main import run


def table(columns, *rows):
    return "".join(f"{line}\n" for line in ["table t", columns, *rows, "end"])


def printed(*lines):
    return "".join(f"{line}\n" for line in lines) + "\n", 0


@pytest.mark.parametrize(
    "number, expected",
    [
        ("3.50", "3.5"),
        ("1.005", "1.01"),
        ("-1.005", "-1.01"),
        ("007", "7"),
        ("12.00", "12"),
        ("-0.001", "0"),
        ("0", "0"),
        ("-0", "0"),
        ("-000.000", "0"),
        ("0.005", "0.01"),
        ("-0.005", "-0.01"),
        ("0.0049999999999999999999999999999999", "0"),
        ("1.025", "1.03"),
        ("2.675", "2.68"),
        ("1.00499999999999999999999999999999999", "1"),
        ("9.995", "10"),
        ("-99.999", "-100"),
        ("100", "100"),
        ("-10.10", "-10.1"),
        ("-007.50", "-7.5"),
        ("00.5", "0.5"),
        ("0.0000001", "0"),
        ("123456789012345678901234567890.125", "123456789012345678901234567890.13"),
        ("1" + "0" * 50, "1" + "0" * 50),
    ],
)
def test_numbers_are_shown_rounded(number, expected):
    assert run(table("a", number) + "from t\n") == printed("a", expected)


@pytest.mark.parametrize(
    "text",
    ["+1.005", ".500", "1.", "1.500a", "1 000.000", "1e3", "- 1", "--1"],
)
def test_texts_are_kept_as_written(text):
    assert run(table("a", text) + "from t\n") == printed("a", text)


def test_numbers_in_the_header_are_rounded():
    text = table("007, 1.005, x1.50", "1, 2, 3")
    assert run(text + "from t\n") == printed("7,1.01,x1.50", "1,2,3")


@pytest.mark.parametrize(
    "stages, rows",
    [
        ("where a = 1", []),
        ("where a = 1.001", ["1"]),
        ("where a > 1.001", ["1"]),
        ("where a != b", ["1", "1"]),
        ("sort a desc | where a > 1.0015", ["1"]),
    ],
)
def test_the_exact_value_is_compared(stages, rows):
    text = table("a, b", "1.001, 1.002", "1.002, 1.001")
    query = f"from t | {stages} | select a\n"
    assert run(text + query) == printed("a", *rows)


def test_the_exact_value_is_sorted_by():
    text = table("a, n", "1.002, x", "1.001, y", "1.003, z")
    query = "from t | sort a | select n, a\n"
    assert run(text + query) == printed("n,a", "y,1", "x,1", "z,1")
