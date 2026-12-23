import pytest
from test_faults import run
from test_plan import planned, planned_for

from faults import Fault
from jobs import parse_jobs


def test_example_of_the_requirement():
    text = b"build 50 due=50\npaint 20 build due=1h\n"
    output = b"0 50 build 1\n50 70 paint 1 late 10\n"
    assert run(text, "plan", "--workers", "1") == (0, output, b"")


@pytest.mark.parametrize(
    "due, line",
    [
        ("0", "0 10 a late 10\n"),
        ("9", "0 10 a late 1\n"),
        ("10", "0 10 a\n"),
        ("11", "0 10 a\n"),
        ("99999", "0 10 a\n"),
    ],
)
def test_late_only_after_the_due_time(due, line):
    assert planned(f"a 10 due={due}") == line


def test_due_time_has_no_influence_on_the_plan():
    assert planned("a 5\nb 5 due=0") == "0 5 a\n5 10 b late 10\n"


def test_late_stands_after_the_worker():
    text = "a 5 due=1\nb 3 due=1"
    assert planned_for(2, text) == "0 5 a 1 late 4\n0 3 b 2 late 2\n"


@pytest.mark.parametrize(
    "word, message",
    [
        ("due=", "bad setting due="),
        ("due=100000", "bad setting due=100000"),
        ("due=1h60m", "bad setting due=1h60m"),
        ("Due=1", "unknown setting Due=1"),
        ("due=1 due=2", "repeated setting due=2"),
    ],
)
def test_reports_faulty_due_times(word, message):
    with pytest.raises(Fault) as caught:
        parse_jobs(f"a 1 {word}")
    assert str(caught.value) == f"line 1: {message}"


def test_clock_leaves_the_minutes_late_as_they_are():
    result = run(b"a 90 due=1h\n", "plan", "--clock", "08:00")
    assert result == (0, b"08:00 09:30 a late 30\n", b"")


@pytest.mark.parametrize(
    "text, count",
    [(b"", 0), (b"a 5 due=5\n", 0), (b"a 5 due=4\nb 5 due=9\nc 5\n", 2)],
)
def test_summary_ends_with_the_number_of_late_jobs(text, count):
    code, output, errors = run(text, "summary")
    assert (code, errors) == (0, b"")
    assert output.endswith(f"idle 0\nlate {count}\n".encode())
