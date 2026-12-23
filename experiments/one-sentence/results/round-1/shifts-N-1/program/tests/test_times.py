import pytest

from faults import Fault
from jobs import parse_jobs
from plan import format_plan, plan_jobs
from times import read_minutes


@pytest.mark.parametrize(
    "word, minutes",
    [
        ("450", 450),
        ("450m", 450),
        ("7h", 420),
        ("7h30m", 450),
        ("0", 0),
        ("0h0m", 0),
        ("00007h00059m", 479),
        ("99999m", 99999),
        ("99999h", 5999940),
        ("1666h39m", 99999),
    ],
)
def test_allowed_forms(word, minutes):
    assert read_minutes(word) == minutes


@pytest.mark.parametrize(
    "word",
    [
        "", "h", "m", "7h30", "1.5h", "30m7h", "7h60m", "7H", "450M", "7h30M",
        "100000", "100000m", "100000h", "1h000001m", "-5", "+5", "7h ", "7h\n",
        "7hm", "7m30m", "7h7h", "\u0667h",
    ],
)
def test_faulty_words(word):
    assert read_minutes(word) is None


def test_job_lengths_take_every_form():
    jobs = parse_jobs("a 450\nb 450m\nc 7h\nd 7h30m\ne 1666h39m")
    assert [job.minutes for job in jobs] == [450, 450, 420, 450, 99999]


@pytest.mark.parametrize(
    "word", ["1667h", "0h0m", "0m", "0h", "99999h", "7h30", "1.5h", "30m7h", "1H"]
)
def test_bad_job_length_quotes_the_word(word):
    with pytest.raises(Fault) as fault:
        parse_jobs(f"a {word}")
    assert str(fault.value) == f"line 1: bad length {word}"


def test_plan_shows_whole_minutes():
    text = "build 1h30m\npaint 45m build\n"
    assert format_plan(plan_jobs(parse_jobs(text))) == "0 90 build\n90 135 paint\n"
