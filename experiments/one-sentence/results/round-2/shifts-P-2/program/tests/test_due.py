import pytest
from running import assert_fault, assert_output, assert_plan, run

EXAMPLE = "build 50 due=50\npaint 20 build due=1h\n"


def test_example():
    assert_output(run(EXAMPLE, "plan", "--workers", "1"),
                  "0 50 build 1", "50 70 paint 1 late 10")


def test_late_without_a_worker():
    assert_plan(EXAMPLE, "0 50 build", "50 70 paint late 10")


def test_late_minutes_stay_minutes_with_a_clock():
    result = run(EXAMPLE, "plan", "--clock", "23:00", "--workers", "1")
    assert_output(result, "23:00 23:50 build 1",
                  "23:50 00:10+1 paint 1 late 10")


@pytest.mark.parametrize("due, ending", [
    ("0", " late 60"), ("59", " late 1"), ("60", ""), ("61", ""),
    ("1h", ""), ("0h59m", " late 1"), ("99999", ""), ("1666h39m", ""),
])
def test_late_only_after_the_due_time(due, ending):
    assert_plan(f"a 60 due={due}\n", f"0 60 a{ending}")


def test_due_time_is_counted_from_minute_0_not_from_the_start():
    assert_plan("a 5 after=100 due=10\n", "100 105 a late 95")


def test_due_time_has_no_influence_on_the_plan():
    assert_plan("a 10\nb 10 due=10\n", "0 10 a", "10 20 b late 10")


@pytest.mark.parametrize("command", ["plan", "summary"])
def test_late_jobs_leave_the_exit_code_0(command):
    assert run("a 2 due=1\n", command).returncode == 0


def test_summary_counts_the_late_jobs():
    text = "a 10 due=9\nb 10 due=20\nc 10 due=0\nd 10\n"
    assert_output(run(text, "summary"), "jobs 4", "end 40", "work 40",
                  "worker 1 busy 40 idle 0", "late 2")


@pytest.mark.parametrize("word", [
    "due=", "due=x", "due=-1", "due=100000", "due=1666h40m", "due=1h60m",
    "due=12:00", "due==1",
])
def test_bad_due_time(word):
    assert_fault(run(f"a 1 {word}\n", "plan"), 1,
                 f"line 1: bad setting {word}")


def test_repeated_due_time():
    assert_fault(run("a 1 due=1 due=1\n", "summary"), 1,
                 "line 1: repeated setting due=1")


def test_key_keeps_its_case():
    assert_fault(run("a 1 Due=1\n", "plan"), 1,
                 "line 1: unknown setting Due=1")
