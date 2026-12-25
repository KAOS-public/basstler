import pytest

from running import assert_fault, assert_output, run_command


def assert_clock(command, clock, text, *lines):
    assert_output(run_command(text, [command, "--clock", clock]), lines)


def test_plan_shows_times_of_day():
    assert_clock(
        "plan", "22:30", "build 1h\npaint 45 build",
        "22:30 23:30 build", "23:30 00:15+1 paint",
    )


@pytest.mark.parametrize(
    "clock, length, end",
    [
        ("00:00", "1", "00:01"),
        ("00:00", "1439", "23:59"),
        ("00:00", "24h", "00:00+1"),
        ("23:59", "1", "00:00+1"),
        ("09:00", "48h15m", "09:15+2"),
        ("23:59", "99999", "10:38+70"),
    ],
)
def test_days_after_minute_0(clock, length, end):
    assert_clock("plan", clock, f"a {length}", f"{clock} {end} a")


def test_workers_stay_numbers():
    result = run_command("a 5", ["plan", "--clock", "08:05", "--workers", "1"])
    assert_output(result, ["08:05 08:10 a 1"])


def test_after_is_still_read_in_minutes():
    assert_clock("plan", "12:00", "a 5 after=1h", "13:00 13:05 a")


def test_summary_changes_only_the_end():
    result = run_command(
        "build 40\nsweep 20\npaint 20 build",
        ["summary", "--workers", "2", "--clock", "23:30"],
    )
    assert_output(result, [
        "jobs 3",
        "end 00:30+1",
        "work 80",
        "worker 1 busy 60 idle 0",
        "worker 2 busy 20 idle 40",
        "late 0",
    ])


def test_end_without_jobs_is_minute_0():
    assert_clock(
        "summary", "07:00", "",
        "jobs 0", "end 07:00", "work 0", "worker 1 busy 0 idle 0", "late 0",
    )


@pytest.mark.parametrize(
    "word",
    [
        "", "24:00", "23:60", "7:00", "07:0", "007:00", "07:000", "0700",
        "07.00", "07:00+1", " 07:00", "07:00\n", "450", "7h", "--clock",
        "\u0660\u0667:00", b"\xff",
    ],
)
def test_bad_clock(word):
    result = run_command("!", ["plan", "--clock", word])
    assert_fault(result, 2, b"bad value for --clock")


@pytest.mark.parametrize(
    "arguments, fault",
    [
        (["plan", "--clock"], b"missing value for --clock"),
        (["plan", "--clock", "01:00", "--clock", "x"],
         b"repeated option --clock"),
    ],
)
def test_clock_option_faults(arguments, fault):
    assert_fault(run_command("", arguments), 2, fault)


def test_quoted_words_stay_as_written():
    result = run_command("a 0h", ["plan", "--clock", "10:00"])
    assert_fault(result, 1, b"line 1: bad length 0h")
