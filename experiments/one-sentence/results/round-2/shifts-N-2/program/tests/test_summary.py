import pytest

from running import assert_fault, assert_output, run_command


def assert_summary(text, arguments, *lines):
    assert_output(run_command(text, ["summary", *arguments]), lines)


def test_example_of_the_requirement():
    assert_summary(
        "build 40\nsweep 20\npaint 20 build", ["--workers", "2"],
        "jobs 3", "end 60", "work 80",
        "worker 1 busy 60 idle 0", "worker 2 busy 20 idle 40", "late 0",
    )


def test_one_worker_line_without_the_option():
    assert_summary(
        "a 1h\nb 30m", [],
        "jobs 2", "end 90", "work 90", "worker 1 busy 90 idle 0", "late 0",
    )


def test_workers_without_a_job_are_listed():
    assert_summary(
        "a 5", ["--workers", "3"],
        "jobs 1", "end 5", "work 5", "worker 1 busy 5 idle 0",
        "worker 2 busy 0 idle 5", "worker 3 busy 0 idle 5", "late 0",
    )


def test_waiting_for_a_dependency_is_idle_time():
    assert_summary(
        "a 3\nb 1\nc 2 a", ["--workers", "2"],
        "jobs 3", "end 5", "work 6",
        "worker 1 busy 5 idle 0", "worker 2 busy 1 idle 4", "late 0",
    )


def test_priority_changes_the_plan_summed_up():
    assert_summary(
        "a 1\nb 1\nc 5 prio=9", ["--workers", "2"],
        "jobs 3", "end 5", "work 7",
        "worker 1 busy 5 idle 0", "worker 2 busy 2 idle 3", "late 0",
    )


@pytest.mark.parametrize("text", ["", "\n# nothing\n"])
def test_text_without_jobs(text):
    assert_summary(
        text, ["--workers", "2"],
        "jobs 0", "end 0", "work 0",
        "worker 1 busy 0 idle 0", "worker 2 busy 0 idle 0", "late 0",
    )


@pytest.mark.parametrize(
    "text, arguments, code, fault",
    [
        ("a", [], 1, b"line 1: no length"),
        ("a 1 a", [], 1, b"cycle a a"),
        ("a", ["--workers", "0"], 2, b"bad value for --workers"),
    ],
)
def test_faults(text, arguments, code, fault):
    assert_fault(run_command(text, ["summary", *arguments]), code, fault)
