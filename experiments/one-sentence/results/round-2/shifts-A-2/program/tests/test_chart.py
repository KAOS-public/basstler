import pytest

from test_faults import assert_argument_fault
from test_plan import assert_output

EXAMPLE = "build 30\nsweep 15\n@pause 30 5\npaint 20 build\n"


def assert_chart(text, expected, *options):
    assert_output(text, expected, "chart", *options)


def test_example():
    assert_chart(
        EXAMPLE, "from 0 to 55 step 10\n1 ######\n2 ##.=..\n",
        "--step", "10", "--workers", "2")


def test_default_step():
    assert_chart("a 31\n", "from 0 to 31 step 15\n1 ###\n")


@pytest.mark.parametrize("text", ["", "@pause 0 5\n", "@worker Ann\n"])
def test_without_jobs(text):
    assert_chart(text, "from 0 to 0 step 15\n")


def test_names_filled_up_in_worker_order():
    assert_chart(
        "@worker Bartholomew\n@worker Al\na 2 on=Al\n",
        "from 0 to 2 step 1\nBartholomew ..\nAl          ##\n",
        "--step", "1")


def test_only_the_workers_there_set_the_width():
    assert_chart(
        "@worker Al\n@worker Bartholomew\na 1\n",
        "from 0 to 1 step 15\nAl #\n", "--workers", "1")


@pytest.mark.parametrize(
    "text, end, row",
    [
        # A job in part of a step wins over a pause in it.
        ("@pause 0 5\na 5\n", 10, "#"),
        # Jobs and a pause that meet at the edges of the steps.
        ("a 10\n@pause 10 10\nb 10\n", 30, "#=#"),
        # A pause in part of a step only.
        ("a 9\n@pause 9 12\nb 9\n", 30, "#=#"),
        ("a 5 after=25\n@pause 19 2\n", 30, ".=#"),
    ],
)
def test_marks(text, end, row):
    assert_chart(
        text, f"from 0 to {end} step 10\n1 {row}\n", "--step", "10")


def test_pause_after_the_end_is_not_in_the_cut_off_step():
    assert_chart(
        "@worker A\n@worker B\na 12\nb 1\n@pause 12 3\n",
        "from 0 to 12 step 10\nA ##\nB #.\n", "--step", "10")


def test_clock_writes_the_points_in_time_only():
    assert_chart(
        "a 90\n", "from 23:00 to 00:30+1 step 60\n1 ##\n",
        "--clock", "23:00", "--step", "1h")


@pytest.mark.parametrize("value, step", [("1", 1), ("99999", 99999)])
def test_limits_of_step(value, step):
    assert_chart("a 1\n", f"from 0 to 1 step {step}\n1 #\n", "--step", value)


@pytest.mark.parametrize("value", ["", "0", "100000", "-1", "1.5", "x"])
def test_bad_step(value):
    assert_argument_fault(
        "a 1\n", ("chart", "--step", value), "bad value for --step")


def test_missing_and_repeated_step():
    assert_argument_fault(
        "a 1\n", ("chart", "--step"), "missing value for --step")
    assert_argument_fault(
        "a 1\n", ("chart", "--step", "1", "--step", "2"),
        "repeated option --step")
