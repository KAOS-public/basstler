"""Points in time shown as time of day."""

import pytest

from test_faults import assert_fault
from test_plan import assert_plan, run
from test_summary import assert_summary


def clock(value):
    return ("--clock", value)


def test_the_example_of_the_requirement():
    assert_plan(
        "build 1h\npaint 45 build\n",
        "22:30 23:30 build",
        "23:30 00:15+1 paint",
        options=clock("22:30"),
    )


@pytest.mark.parametrize(
    "value, length, end",
    [
        ("00:00", 1, "00:01"),
        ("00:00", 1439, "23:59"),
        ("00:00", 1440, "00:00+1"),
        ("23:59", 1, "00:00+1"),
        ("09:00", 2895, "09:15+2"),
        ("23:59", 99999, "10:38+70"),
    ],
)
def test_end_of_a_job(value, length, end):
    assert_plan(f"a {length}\n", f"{value} {end} a", options=clock(value))


def test_worker_numbers_stay_and_options_go_in_any_order():
    for options in [
        ("--workers", "2", "--clock", "08:05"),
        ("--clock", "08:05", "--workers", "2"),
    ]:
        assert_plan(
            "a 2\nb 1\n",
            "08:05 08:07 a 1",
            "08:05 08:06 b 2",
            options=options,
        )


def test_after_is_still_given_in_minutes():
    assert_plan("a 5 after=1h\n", "11:00 11:05 a", options=clock("10:00"))


def test_only_the_end_of_the_summary_is_a_point_in_time():
    assert_summary(
        "a 1h\nb 30\n",
        "jobs 2",
        "end 00:30+1",
        "work 90",
        "worker 1 busy 60 idle 0",
        "worker 2 busy 30 idle 30",
        options=("--workers", "2", "--clock", "23:30"),
    )


def test_the_end_of_an_empty_summary():
    assert_summary(
        "",
        "jobs 0",
        "end 00:00",
        "work 0",
        "worker 1 busy 0 idle 0",
        options=clock("00:00"),
    )


@pytest.mark.parametrize(
    "value",
    [
        "24:00",
        "23:60",
        "99:99",
        "9:00",
        "09:0",
        "009:00",
        "09:000",
        "0900",
        "09.00",
        "09:00:00",
        " 09:00",
        "09:00 ",
        "09:00\n",
        "+9:00",
        "-1:00",
        "9h",
        "540",
        "٠٩:٠٠",
        "",
        "--workers",
    ],
)
@pytest.mark.parametrize("command", ["plan", "summary"])
def test_bad_values(command, value):
    result = run("a 1\n", command, *clock(value))
    assert_fault(result, 2, "bad value for --clock")


@pytest.mark.parametrize(
    "arguments, fault",
    [
        (["--clock"], "missing value for --clock"),
        (["--clock", "01:00", "--clock", "01:00"], "repeated option --clock"),
    ],
)
def test_faulty_use_of_the_option(arguments, fault):
    assert_fault(run("a 1\n", "plan", *arguments), 2, fault)


def test_words_quoted_in_an_error_stay_as_written():
    result = run("a 1 after=x\n", "plan", *clock("12:00"))
    assert_fault(result, 1, "line 1: bad setting after=x")
