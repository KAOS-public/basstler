import pytest
from running import assert_fault, assert_output, run

from times import format_point, parse_time_of_day

EXAMPLE = "build 1h\npaint 45 build\n"


def assert_clock(text, clock, *lines):
    assert_output(run(text, "plan", "--clock", clock), *lines)


def test_example():
    assert_clock(EXAMPLE, "22:30",
                 "22:30 23:30 build", "23:30 00:15+1 paint")


@pytest.mark.parametrize("word, minutes", [
    ("00:00", 0), ("00:01", 1), ("09:15", 555), ("19:59", 1199),
    ("20:00", 1200), ("23:59", 1439),
])
def test_minutes_of_a_time_of_day(word, minutes):
    assert parse_time_of_day(word) == minutes


@pytest.mark.parametrize("word", [
    "", "24:00", "23:60", "99:99", "9:15", "09:5", "009:15", "09:015",
    "0915", "09.15", "09:15:00", " 09:15", "09:15 ", "09:15\n", "+9:15",
    "-1:00", "09:15+1", "9h", "555", "٠٩:15", "09：15", "--workers",
])
def test_faulty_time_of_day(word):
    assert_fault(run("?\n", "plan", "--clock", word), 2,
                 "bad value for --clock")


@pytest.mark.parametrize("point, clock, written", [
    (0, 0, "00:00"), (1439, 0, "23:59"), (1440, 0, "00:00+1"),
    (1, 1439, "00:00+1"), (2880, 555, "09:15+2"), (1440, 1439, "23:59+1"),
    (5999999, 0, "15:59+4166"), (0, None, "0"), (1500, None, "1500"),
])
def test_written_point(point, clock, written):
    assert format_point(point, clock) == written


@pytest.mark.parametrize("command", ["plan", "summary"])
@pytest.mark.parametrize("arguments, message", [
    (("--clock",), "missing value for --clock"),
    (("--clock", "1:00"), "bad value for --clock"),
    (("--clock", "01:00", "--clock", "x"), "repeated option --clock"),
    (("--Clock", "01:00"), "unknown option --Clock"),
    (("--clock=01:00",), "unknown option --clock=01:00"),
])
def test_faulty_option(command, arguments, message):
    assert_fault(run("", command, *arguments), 2, message)


@pytest.mark.parametrize("arguments", [
    ("--clock", "23:00", "--workers", "2"),
    ("--workers", "2", "--clock", "23:00"),
])
def test_with_workers_in_either_order(arguments):
    assert_output(run("a 1h\nb 30\n", "plan", *arguments),
                  "23:00 00:00+1 a 1", "23:00 23:30 b 2")


def test_summary_changes_only_the_end():
    result = run("a 25h\nb 30 after=1h\n", "summary",
                 "--clock", "23:00", "--workers", "2")
    assert_output(result, "jobs 2", "end 00:00+2", "work 1530",
                  "worker 1 busy 1500 idle 0",
                  "worker 2 busy 30 idle 1470", "late 0")


def test_end_of_a_summary_without_jobs_is_minute_0():
    assert_output(run("", "summary", "--clock", "08:05"), "jobs 0",
                  "end 08:05", "work 0", "worker 1 busy 0 idle 0",
                  "late 0")


def test_after_stays_minutes_from_the_start():
    assert_clock("a 5 after=90\n", "23:00", "00:30+1 00:35+1 a")


@pytest.mark.parametrize("text, message", [
    ("a 0m\n", "line 1: bad length 0m"),
    ("a 1 after=1:00\n", "line 1: bad setting after=1:00"),
    ("a 1:00\n", "line 1: bad length 1:00"),
    ("a 1 a\n", "cycle a a"),
])
def test_errors_stay_as_written(text, message):
    assert_fault(run(text, "plan", "--clock", "12:00"), 1, message)
