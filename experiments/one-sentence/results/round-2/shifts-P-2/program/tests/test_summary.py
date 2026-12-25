import pytest
from running import assert_fault, assert_output, run


def assert_summary(text, arguments, *lines):
    """None of these texts has a late job."""
    assert_output(run(text, "summary", *arguments), *lines, "late 0")


def test_example():
    assert_summary("build 40\nsweep 20\npaint 20 build\n", ("--workers", "2"),
                   "jobs 3", "end 60", "work 80",
                   "worker 1 busy 60 idle 0", "worker 2 busy 20 idle 40")


def test_without_the_option_there_is_worker_1():
    assert_summary("a 1h\nb 30m a\n", (),
                   "jobs 2", "end 90", "work 90", "worker 1 busy 90 idle 0")


@pytest.mark.parametrize("text", ["", "\n  \n", "# a 1\n"])
def test_text_without_jobs(text):
    assert_summary(text, (), "jobs 0", "end 0", "work 0",
                   "worker 1 busy 0 idle 0")
    assert_summary(text, ("--workers", "2"), "jobs 0", "end 0", "work 0",
                   "worker 1 busy 0 idle 0", "worker 2 busy 0 idle 0")


def test_workers_without_a_job_are_listed():
    assert_summary("a 5\n", ("--workers", "3"),
                   "jobs 1", "end 5", "work 5", "worker 1 busy 5 idle 0",
                   "worker 2 busy 0 idle 5", "worker 3 busy 0 idle 5")


def test_end_is_of_the_job_ending_last_not_of_the_one_starting_last():
    # c starts last, on worker 2, but a ends after it.
    assert_summary("a 9\nb 1\nc 1 b\n", ("--workers", "2"),
                   "jobs 3", "end 9", "work 11",
                   "worker 1 busy 9 idle 0", "worker 2 busy 2 idle 7")


def test_waiting_between_jobs_is_idle():
    # Worker 2 does b, waits for a, then does d.
    assert_summary("a 5\nb 1\nc 4 a\nd 2 a\n", ("--workers", "2"),
                   "jobs 4", "end 9", "work 12",
                   "worker 1 busy 9 idle 0", "worker 2 busy 3 idle 6")


@pytest.mark.parametrize("text, arguments, exit_code, message", [
    ("?\n", ("--other",), 2, "unknown option --other"),
    ("?\n", ("extra",), 2, "unexpected argument extra"),
    ("?\n", ("--workers",), 2, "missing value for --workers"),
    ("?\n", ("--workers", "0"), 2, "bad value for --workers"),
    ("a\n", (), 1, "line 1: no length"),
    ("a 1 a\n", (), 1, "cycle a a"),
])
def test_faults_are_those_of_plan(text, arguments, exit_code, message):
    assert_fault(run(text, "summary", *arguments), exit_code, message)


@pytest.mark.parametrize("command", ["Summary", "SUMMARY"])
def test_command_keeps_its_case(command):
    assert_fault(run("", command), 2, f"unknown command {command}")
