import pytest
from test_main import run


def answer(table, query="from t"):
    out, code = run(f"table t\n{table}end\n{query}\n")
    assert code == 0
    return out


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
        ("-0.005", "-0.01"),
        ("0.004999999999999999999999999999999999", "0"),
        ("2.675", "2.68"),
        ("0.125", "0.13"),
        ("1.0049999999999999999999999999999999", "1"),
        ("9.995", "10"),
        ("-99.999", "-100"),
        ("100", "100"),
        ("0.50", "0.5"),
        ("-007.10", "-7.1"),
        ("000", "0"),
        ("1" * 60 + ".005", "1" * 60 + ".01"),
        ("9" * 5000 + ".995", "1" + "0" * 5000),
    ],
)
def test_numbers_are_rounded_for_showing(written, shown):
    assert answer(f"v\n{written}\n") == f"v\n{shown}\n\n"


@pytest.mark.parametrize(
    "text", ["+1.500", ".500", "1.", "1.500e3", "- 1.500", "v1.500"]
)
def test_texts_are_not_rounded(text):
    assert answer(f"v\n{text}\n") == f"v\n{text}\n\n"


def test_numbers_in_quotes_are_texts_and_not_rounded():
    assert answer('v\n"1.500"\n') == "v\n1.500\n\n"


def test_numbers_in_headings_are_shown_the_same_way():
    assert answer("007, 1.005, Name\n") == "7,1.01,Name\n\n"


@pytest.mark.parametrize(
    "stages, kept",
    [
        ("where v = 1", ""),
        ("where v = 1.001", "1,a\n"),
        ("where v != w", "1,a\n1,b\n"),
        ("where v > 1.001", "1,b\n"),
        ("sort v desc", "1,b\n1,a\n"),
        ("select v, w | where v < 1.002", "1,a\n"),
    ],
)
def test_exact_values_are_used_in_all_stages(stages, kept):
    table = "v, w\n1.001, a\n1.002, b\n"
    assert answer(table, f"from t | {stages}") == f"v,w\n{kept}\n"
