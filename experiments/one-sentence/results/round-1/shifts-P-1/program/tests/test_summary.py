"""The totals that the command summary prints."""

import pytest

from test_faults import assert_fault
from test_plan import run


def assert_summary(text, *lines, options=(), late=0):
    result = run(text, "summary", *options)
    assert result.returncode == 0
    assert result.stderr == ""
    expected = [*lines, f"late {late}"]
    assert result.stdout == "".join(line + "\n" for line in expected)


def test_the_example_of_the_requirement():
    assert_summary(
        "build 40\nsweep 20\npaint 20 build\n",
        "jobs 3",
        "end 60",
        "work 80",
        "worker 1 busy 60 idle 0",
        "worker 2 busy 20 idle 40",
        options=("--workers", "2"),
    )


def test_without_workers_there_is_only_worker_1():
    assert_summary(
        "a 1h\nb 30m a prio=9\n",
        "jobs 2",
        "end 90",
        "work 90",
        "worker 1 busy 90 idle 0",
    )


def test_workers_without_a_job_are_listed():
    assert_summary(
        "a 5\n",
        "jobs 1",
        "end 5",
        "work 5",
        "worker 1 busy 5 idle 0",
        "worker 2 busy 0 idle 5",
        "worker 3 busy 0 idle 5",
        options=("--workers", "3"),
    )


def test_waiting_between_jobs_counts_as_idle():
    # Worker 2 is done with b at minute 2, but d has to wait for a until 10.
    assert_summary(
        "a 10\nb 2\nc 3 a\nd 4 a\n",
        "jobs 4",
        "end 14",
        "work 19",
        "worker 1 busy 14 idle 0",
        "worker 2 busy 5 idle 9",
        options=("--workers", "2"),
    )


@pytest.mark.parametrize("text", ["", "\n  \n", "# only a comment\n"])
def test_text_without_jobs(text):
    assert_summary(
        text,
        "jobs 0",
        "end 0",
        "work 0",
        "worker 1 busy 0 idle 0",
        "worker 2 busy 0 idle 0",
        options=("--workers", "2"),
    )


@pytest.mark.parametrize(
    "text, arguments, code, fault",
    [
        ("a 1 a", [], 1, "cycle a a"),
        ("a x", [], 1, "line 1: bad length x"),
        ("a x", ["--workers", "0"], 2, "bad value for --workers"),
        ("a 1", ["--other"], 2, "unknown option --other"),
        ("a 1", ["extra"], 2, "unexpected argument extra"),
    ],
)
def test_faults_are_reported_as_by_plan(text, arguments, code, fault):
    assert_fault(run(text, "summary", *arguments), code, fault)
