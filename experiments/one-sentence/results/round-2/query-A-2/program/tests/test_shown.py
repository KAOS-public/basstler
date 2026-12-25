"""How numbers are shown, and that showing them changes no value."""

import pytest

from test_main import run


def table_of(*cells):
    return "table t\nv\n" + "".join(f"{cell}\n" for cell in cells) + "end\n"


def check(cells, stages, shown):
    printed = "".join(f"{line}\n" for line in ["v", *shown])
    assert run(table_of(*cells) + f"from t{stages}\n") == (printed + "\n", 0)


@pytest.mark.parametrize(
    "written, shown",
    [
        ("3.50", "3.5"),
        ("1.005", "1.01"),
        ("-1.005", "-1.01"),
        ("007", "7"),
        ("12.00", "12"),
        ("-0.001", "0"),
        ("-0", "0"),
        ("-0.00", "0"),
        ("-0.005", "-0.01"),
        ("0.125", "0.13"),
        ("1.00499999999999999999999999999999", "1"),
        ("-007.10", "-7.1"),
        ("100", "100"),
        ("9.995", "10"),
        ("0.05", "0.05"),
        ("0.0000001", "0"),
        (
            "1234567890123456789012345678901234567890.125",
            "1234567890123456789012345678901234567890.13",
        ),
    ],
)
def test_numbers(written, shown):
    check([written], "", [shown])


@pytest.mark.parametrize("text", ["1.", ".5", "+1.500", "3.50 kg", "1e3"])
def test_texts_are_shown_as_written(text):
    check([text], "", [text])


def test_numeric_headings_are_shown_like_numbers():
    text = "table t\n007,Name,1.005\n1,2,3\nend\nfrom t\n"
    assert run(text) == ("7,Name,1.01\n1,2,3\n\n", 0)


@pytest.mark.parametrize(
    "stages, shown",
    [
        (" | where v = 1", []),
        (" | where v = 1.001", ["1"]),
        (" | where v > 1.001", ["1"]),
        (" | sort v", ["1", "1"]),
        (" | where v != 1.002 | where v < 1.0015", ["1"]),
    ],
)
def test_comparisons_use_exact_values(stages, shown):
    check(["1.002", "1.001"], stages, shown)


def test_sort_uses_exact_values_in_later_stages():
    text = "table t\nv,n\n1.002,b\n1.001,a\nend\n"
    out = run(text + "from t | select v, n | sort v | select n, v\n")
    assert out == ("n,v\na,1\nb,1\n\n", 0)
