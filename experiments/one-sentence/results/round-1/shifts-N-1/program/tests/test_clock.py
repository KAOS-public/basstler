import pytest
from test_faults import run

from faults import ArgumentFault
from options import Options, read_options
from times import format_point


@pytest.mark.parametrize(
    "word, minutes",
    [("00:00", 0), ("09:05", 545), ("19:59", 1199), ("23:59", 1439)],
)
def test_reads_the_time_of_day(word, minutes):
    assert read_options(["--clock", word]) == Options(clock=minutes)


@pytest.mark.parametrize(
    "word",
    ["24:00", "23:60", "9:00", "09:5", "009:00", "09:000", "0900", "09.00", "9h"]
    + ["540", "540m", " 09:00", "09:00\n", "09:00+1", "-1:00", "٠٩:00", ""],
)
def test_refuses_any_other_form(word):
    with pytest.raises(ArgumentFault, match="^bad value for --clock$"):
        read_options(["--clock", word])


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["--clock"], "missing value for --clock"),
        (["--clock", "00:00", "--clock", "x"], "repeated option --clock"),
    ],
)
def test_clock_is_an_option_like_the_others(arguments, message):
    with pytest.raises(ArgumentFault, match=f"^{message}$"):
        read_options(arguments)


@pytest.mark.parametrize(
    "minute, clock, shown",
    [
        (90, None, "90"),
        (0, 0, "00:00"),
        (1439, 0, "23:59"),
        (1440, 0, "00:00+1"),
        (1, 1439, "00:00+1"),
        (2 * 1440 + 15, 9 * 60, "09:15+2"),
        (99999, 0, "10:39+69"),
    ],
)
def test_shows_a_point_in_time(minute, clock, shown):
    assert format_point(minute, clock) == shown


@pytest.mark.parametrize(
    "arguments, output",
    [
        (
            ["plan", "--clock", "22:30"],
            b"22:30 23:30 build\n23:30 00:15+1 paint\n",
        ),
        (
            ["plan", "--clock", "22:30", "--workers", "1"],
            b"22:30 23:30 build 1\n23:30 00:15+1 paint 1\n",
        ),
        (
            ["summary", "--workers", "2", "--clock", "22:30"],
            b"jobs 2\nend 00:15+1\nwork 105\n"
            b"worker 1 busy 105 idle 0\nworker 2 busy 0 idle 105\nlate 0\n",
        ),
    ],
)
def test_commands_show_time_of_day(arguments, output):
    assert run(b"build 1h\npaint 45 build\n", *arguments) == (0, output, b"")


def test_end_of_no_jobs_is_the_time_at_minute_0():
    output = b"jobs 0\nend 07:00\nwork 0\nworker 1 busy 0 idle 0\nlate 0\n"
    assert run(b"", "summary", "--clock", "07:00") == (0, output, b"")


def test_earliest_start_still_counts_from_minute_0():
    result = run(b"a 5 after=1h\n", "plan", "--clock", "08:00")
    assert result == (0, b"09:00 09:05 a\n", b"")


def test_quoted_words_stay_as_written():
    result = run(b"a 0h0m\n", "plan", "--clock", "08:00")
    assert result == (1, b"", b"error: line 1: bad length 0h0m\n")
