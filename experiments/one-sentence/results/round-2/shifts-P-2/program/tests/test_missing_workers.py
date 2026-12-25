"""--workers with @worker lines: only the first n named workers are there."""

import pytest
from running import assert_fault, assert_output, run

TWO = "@worker Anna\n@worker Bob\nbuild 30\nsweep 10\n"
ALONE = ("0 30 build Anna", "30 40 sweep Anna")
TOGETHER = ("0 30 build Anna", "0 10 sweep Bob")


def test_only_the_first_workers_are_there():
    assert_output(run(TWO, "plan", "--workers", "1"), *ALONE)


@pytest.mark.parametrize("count", ["2", "3", "99"])
def test_no_numbered_workers_are_added(count):
    assert_output(run(TWO, "plan", "--workers", count), *TOGETHER)


def test_the_order_of_introduction_counts_wherever_the_lines_stand():
    text = "a 1\n@worker Zoe\nb 1\n@worker Anna\n"
    assert_output(run(text, "plan", "--workers", "1"),
                  "0 1 a Zoe", "1 2 b Zoe")


def test_summary_leaves_out_the_missing():
    assert_output(run(TWO, "summary", "--workers", "1"),
                  "jobs 2", "end 40", "work 40",
                  "worker Anna busy 40 idle 0", "late 0")


def test_why_sees_the_smaller_plan():
    assert_output(run(TWO, "why", "sweep", "--workers", "1"),
                  "start 30", "ready 0", "delay 30")


def test_clock_and_pauses_still_apply():
    assert_output(run(TWO + "@pause 30 5\n", "plan", "--workers", "1",
                      "--clock", "08:00"),
                  "08:00 08:30 build Anna", "08:30 08:35 @pause",
                  "08:35 08:45 sweep Anna")


@pytest.mark.parametrize("command", [
    ("plan",), ("summary",), ("critical",), ("why", "a"),
])
def test_a_job_on_a_missing_worker(command):
    text = "@worker A\n@worker Bob\na 1 on=bOB\n"
    assert_fault(run(text, *command, "--workers", "1"), 1,
                 "unknown worker bOB")


def test_a_job_on_a_present_worker():
    text = "@worker A\n@worker B\na 1 on=a\n"
    assert_output(run(text, "plan", "--workers", "1"), "0 1 a A")


def test_skills_of_the_missing_do_not_count():
    text = "@worker A\n@worker B x\na 1 needs=x\n"
    assert_fault(run(text, "plan", "--workers", "1"), 1,
                 "no worker can do a")


@pytest.mark.parametrize("line, fault", [
    ("@worker b.c", "bad name b.c"),
    ("@worker B x!", "bad name x!"),
    ("@worker a", "duplicate worker a"),
    ("@worker", "no name"),
])
def test_lines_of_the_missing_are_still_checked(line, fault):
    result = run(f"@worker A\n{line}\n", "plan", "--workers", "1")
    assert_fault(result, 1, f"line 2: {fault}")


def test_duplicate_of_a_missing_worker():
    text = "@worker A\n@worker B\n@worker b\n"
    assert_fault(run(text, "plan", "--workers", "1"), 1,
                 "line 3: duplicate worker b")
