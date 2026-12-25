import pytest
from running import assert_fault, assert_output, assert_plan, run

EXAMPLE = "paint 20 after=1h prio=9\nbuild 50\nsweep 30\nclean 5 paint\n"


def test_example():
    assert_plan(EXAMPLE, "0 50 build", "50 80 sweep",
                "80 100 paint", "100 105 clean")


def test_example_without_sweep_waits_for_the_time():
    assert_plan(EXAMPLE.replace("sweep 30\n", ""),
                "0 50 build", "60 80 paint", "80 85 clean")


@pytest.mark.parametrize("word, start", [
    ("0", 0), ("0m", 0), ("0h", 0), ("90", 90), ("90m", 90),
    ("1h30m", 90), ("99999", 99999), ("1666h39m", 99999),
])
def test_job_may_start_exactly_at_its_time(word, start):
    assert_plan(f"a 1 after={word}\n", f"{start} {start + 1} a")


@pytest.mark.parametrize("word", [
    "", "100000", "1666h40m", "-1", "+1", "x", "1h60m", "1H", "=1",
])
def test_bad_time(word):
    assert_fault(run(f"a 1 after={word}\n", "plan"), 1,
                 f"line 1: bad setting after={word}")


def test_repeated_setting():
    assert_fault(run("a 1 after=1 after=1\n", "plan"), 1,
                 "line 1: repeated setting after=1")


def test_key_keeps_its_case():
    assert_fault(run("a 1 After=1\n", "plan"), 1,
                 "line 1: unknown setting After=1")


def test_held_job_of_high_priority_goes_first_once_its_time_has_come():
    assert_plan("a 10\nb 1\nc 1 after=10 prio=9\n",
                "0 10 a", "10 11 c", "11 12 b")


def test_time_passed_while_waiting_for_needs():
    assert_plan("a 10\nb 1 a after=5\n", "0 10 a", "10 11 b")


def test_time_later_than_the_end_of_the_needs():
    assert_plan("a 1\nb 1 a after=5\n", "0 1 a", "5 6 b")


def test_followers_of_a_held_job_wait_too():
    assert_plan("b 1 a\na 1 after=7\n", "7 8 a", "8 9 b")


def test_idle_worker_starts_a_job_while_another_is_busy():
    assert_output(run("a 10\nb 1 after=3\n", "plan", "--workers", "2"),
                  "0 10 a 1", "3 4 b 2")


def test_release_and_end_at_the_same_minute():
    text = "a 2\nb 3\nc 1 a\nd 1 after=2 prio=9\n"
    assert_output(run(text, "plan", "--workers", "2"),
                  "0 2 a 1", "0 3 b 2", "2 3 d 1", "3 4 c 1")


def test_waiting_is_idle_time():
    assert_output(run("a 5 after=10\n", "summary"),
                  "jobs 1", "end 15", "work 5", "worker 1 busy 5 idle 10",
                  "late 0")
