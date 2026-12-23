import pytest
from test_plan import planned, planned_for

from faults import Fault
from jobs import parse_jobs
from plan import plan_jobs
from summary import format_summary

EXAMPLE = "paint 20 after=1h prio=9\nbuild 50\nsweep 30\nclean 5 paint\n"


@pytest.mark.parametrize(
    "word, minutes",
    [
        ("0", 0),
        ("0h0m", 0),
        ("450m", 450),
        ("7h30m", 450),
        ("99999", 99999),
        ("1666h39m", 99999),
    ],
)
def test_reads_the_earliest_start(word, minutes):
    assert parse_jobs(f"a 1 after={word}")[0].after == minutes


def test_a_job_may_start_at_once_by_default():
    assert parse_jobs("a 1")[0].after is None


@pytest.mark.parametrize(
    "line, message",
    [
        ("a 1 after=", "bad setting after="),
        ("a 1 after=-1", "bad setting after=-1"),
        ("a 1 after=100000", "bad setting after=100000"),
        ("a 1 after=1667h", "bad setting after=1667h"),
        ("a 1 after=7h60m", "bad setting after=7h60m"),
        ("a 1 after=1.5h", "bad setting after=1.5h"),
        ("a 1 After=1", "unknown setting After=1"),
        ("a 1 after=1 after=2", "repeated setting after=2"),
        ("a 1 after=1 after=x", "bad setting after=x"),
    ],
)
def test_reports_faulty_earliest_starts(line, message):
    with pytest.raises(Fault) as caught:
        parse_jobs(line)
    assert str(caught.value) == f"line 1: {message}"


def test_example_of_the_requirement():
    assert planned(EXAMPLE) == "0 50 build\n50 80 sweep\n80 100 paint\n100 105 clean\n"


def test_worker_waits_until_a_job_can_start():
    without_sweep = EXAMPLE.replace("sweep 30\n", "")
    assert planned(without_sweep) == "0 50 build\n60 80 paint\n80 85 clean\n"


def test_job_may_start_exactly_at_its_time():
    assert planned("a 10 after=10 prio=9\nb 10\nc 1") == "0 10 b\n10 20 a\n20 21 c\n"


def test_dependencies_must_be_finished_too():
    assert planned("a 10\nb 1 a after=5") == "0 10 a\n10 11 b\n"
    assert planned("a 10\nb 1 a after=15") == "0 10 a\n15 16 b\n"


def test_free_worker_takes_a_job_when_its_time_comes_while_others_work():
    text = "long 10\nlate 2 after=3"
    assert planned_for(2, text) == "0 10 long 1\n3 5 late 2\n"


def test_jobs_possible_at_the_same_minute_go_by_turn_and_worker():
    # Both workers' jobs end at 5, just when `x` and `y` become possible.
    text = "a 5\nb 5\nx 1 after=5\ny 1 after=5 prio=9"
    expected = "0 5 a 1\n0 5 b 2\n5 6 y 1\n5 6 x 2\n"
    assert planned_for(2, text) == expected


def test_summary_counts_the_waiting_as_idle():
    slots = plan_jobs(parse_jobs("a 5 after=10"))
    output = "jobs 1\nend 15\nwork 5\nworker 1 busy 5 idle 10\nlate 0\n"
    assert format_summary(slots, ["1"]) == output
