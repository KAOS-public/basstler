import pytest

from test_faults import assert_argument_fault
from test_plan import assert_output, run


def test_example():
    assert_output(
        "build 1h\npaint 45 build\n",
        "22:30 23:30 build\n23:30 00:15+1 paint\n",
        "plan", "--clock", "22:30")


@pytest.mark.parametrize(
    "clock, text, expected",
    [
        ("00:00", "a 1\n", "00:00 00:01 a\n"),
        ("09:05", "a 4\n", "09:05 09:09 a\n"),
        ("23:59", "a 1\n", "23:59 00:00+1 a\n"),
        # The first midnight after the start, and the one after it.
        ("12:00", "a 12h\nb 24h a\n",
         "12:00 00:00+1 a\n00:00+1 00:00+2 b\n"),
        ("09:00", "a 15 after=48h\n", "09:00+2 09:15+2 a\n"),
        ("23:59", "a 99999 after=99999\n", "10:38+70 21:17+139 a\n"),
    ],
)
def test_plan_with_clock(clock, text, expected):
    assert_output(text, expected, "plan", "--clock", clock)


@pytest.mark.parametrize(
    "options",
    [("--clock", "23:00", "--workers", "2"),
     ("--workers", "2", "--clock", "23:00")],
)
def test_worker_numbers_stay(options):
    assert_output(
        "a 2h\nb 5\n", "23:00 01:00+1 a 1\n23:00 23:05 b 2\n",
        "plan", *options)


@pytest.mark.parametrize(
    "text, expected",
    [
        # Only the end is a point in time; the rest are lengths.
        ("a 25h\nb 1\n",
         "jobs 2\nend 00:00+2\nwork 1501\n"
         "worker 1 busy 1500 idle 0\nworker 2 busy 1 idle 1499\nlate 0\n"),
        ("",
         "jobs 0\nend 23:00\nwork 0\n"
         "worker 1 busy 0 idle 0\nworker 2 busy 0 idle 0\nlate 0\n"),
    ],
)
def test_summary_with_clock(text, expected):
    assert_output(
        text, expected, "summary", "--clock", "23:00", "--workers", "2")


@pytest.mark.parametrize(
    "value",
    ["", "0000", "0:00", "00:0", "000:00", "00:000", "24:00", "00:60",
     "99:99", "+1:00", "-01:00", " 01:00", "01:00 ", "01:00\n", "01.00",
     "01:00+1", "1h", "60", "٠١:٠٠"],
)
def test_bad_clock(value):
    assert_argument_fault(
        "a 1\n", ("plan", "--clock", value), "bad value for --clock")


@pytest.mark.parametrize(
    "arguments, fault",
    [
        (("plan", "--clock"), "missing value for --clock"),
        (("plan", "--clock", "01:00", "--clock", "01:00"),
         "repeated option --clock"),
    ],
)
def test_clock_argument_fault(arguments, fault):
    assert_argument_fault("a 1\n", arguments, fault)


def test_error_quotes_words_as_written():
    result = run("a 1h60m\n", "plan", "--clock", "10:00")

    assert (result.returncode, result.stdout, result.stderr) == (
        1, "", "error: line 1: bad length 1h60m\n")
