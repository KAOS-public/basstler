import pytest
from running import assert_fault, assert_output, assert_plan, run

from times import parse_minutes


def test_example():
    assert_plan("build 1h30m\npaint 45m build\n",
                "0 90 build", "90 135 paint")


@pytest.mark.parametrize("word, minutes", [
    ("450", 450), ("450m", 450), ("7h", 420), ("7h30m", 450),
    ("0", 0), ("0m", 0), ("0h", 0), ("0h0m", 0), ("0h1m", 1),
    ("007h05m", 425), ("7h0m", 420), ("7h59m", 479), ("7h00059m", 479),
    ("99999", 99999), ("99999m", 99999), ("99999h59m", 5999999),
])
def test_minutes_of_a_word(word, minutes):
    assert parse_minutes(word) == minutes


@pytest.mark.parametrize("word", [
    "", "m", "h", "hm", "7h30", "1.5h", "30m7h", "7h60m", "7h99999m",
    "100000", "100000m", "100000h", "000001h", "1h000001m",
    "7H", "450M", "7h30M", "7hm", "7mm", "7hh", "7h30m1", "7h30mm",
    "7h 30m", " 7h", "7h\n", "-7h", "+7m", "7h-1m", "7s", "1d", "٣h", "1h٣m",
])
def test_faulty_word(word):
    assert parse_minutes(word) is None


@pytest.mark.parametrize("word, end", [
    ("1", 1), ("1m", 1), ("1h", 60), ("99999m", 99999),
    ("1666h", 99960), ("1666h39m", 99999),
])
def test_job_length_in_every_form_up_to_its_limits(word, end):
    assert_plan(f"a {word}\n", f"0 {end} a")


@pytest.mark.parametrize("word", [
    "0m", "0h", "0h0m", "1666h40m", "1667h", "99999h",
    "7h30", "1.5h", "30m7h", "1h60m", "7H",
])
def test_bad_job_length_is_quoted_as_written(word):
    assert_fault(run(f"a {word}\n", "plan"), 1,
                 f"line 1: bad length {word}")


def test_forms_mix_with_needs_settings_comments_and_workers():
    text = "a 1h prio=1# 2h\nb 30m\nc 0h5m a b\n"
    assert_output(run(text, "plan", "--workers", "2"),
                  "0 30 b 1", "0 60 a 2", "60 65 c 1")


@pytest.mark.parametrize("workers", ["1m", "1h"])
def test_number_of_workers_is_no_time(workers):
    assert_fault(run("", "plan", "--workers", workers), 2,
                 "bad value for --workers")
