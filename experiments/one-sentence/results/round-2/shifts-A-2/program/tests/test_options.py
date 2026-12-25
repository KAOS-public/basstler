import pytest

from test_faults import assert_argument_fault
from test_plan import run


@pytest.mark.parametrize(
    "value",
    ["", "0", "00", "100", "001", "-1", "+1", " 1", "1 ", "1\n", "1.0",
     "1_0", "x", "٣"],
)
def test_bad_worker_count(value):
    assert_argument_fault(
        "a 1\n", ("plan", "--workers", value), "bad value for --workers")


@pytest.mark.parametrize("value", ["1", "01", "9", "09", "10", "99"])
def test_good_worker_count(value):
    result = run("a 1\n", "plan", "--workers", value)

    assert (result.returncode, result.stdout, result.stderr) == (
        0, "0 1 a 1\n", "")


def test_text_fault_with_option():
    result = run("a\n", "plan", "--workers", "2")

    assert (result.returncode, result.stdout, result.stderr) == (
        1, "", "error: line 1: no length\n")
