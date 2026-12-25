import pytest

from running import assert_fault, assert_output, run_command

EXAMPLE = "paint 20 after=1h prio=9\nbuild 50\nsweep 30\nclean 5 paint"


def assert_plan(text, *lines, arguments=()):
    assert_output(run_command(text, ["plan", *arguments]), lines)


def test_example_of_the_requirement():
    assert_plan(EXAMPLE, "0 50 build", "50 80 sweep", "80 100 paint",
                "100 105 clean")


def test_worker_waits_if_no_job_can_start():
    assert_plan(EXAMPLE.replace("sweep 30\n", ""),
                "0 50 build", "60 80 paint", "80 85 clean")


def test_job_may_start_exactly_at_its_time():
    assert_plan("a 1 after=10 prio=9\nb 10\nc 1", "0 10 b", "10 11 a",
                "11 12 c")


def test_all_jobs_may_have_to_wait():
    assert_plan("a 1 after=7\nb 1 after=3", "3 4 b", "7 8 a")


def test_time_does_not_let_a_job_start_before_its_dependencies():
    assert_plan("a 1 after=2 b\nb 5", "0 5 b", "5 6 a")


def test_dependency_finished_before_the_time():
    assert_plan("a 1 after=9 b\nb 5", "0 5 b", "9 10 a")


def test_waiting_jobs_of_the_same_time_go_by_priority_then_text():
    assert_plan("a 1 after=4\nb 1 after=4 prio=6\nc 1 after=4",
                "4 5 b", "5 6 a", "6 7 c")


def test_free_worker_takes_a_job_when_its_time_comes():
    assert_plan(
        "long 10\nlate 2 after=3",
        "0 10 long 1", "3 5 late 2",
        arguments=["--workers", "2"],
    )


@pytest.mark.parametrize("word", ["0", "0m", "0h0m"])
def test_time_zero_changes_nothing(word):
    assert_plan(f"a 1 after={word}\nb 1", "0 1 a", "1 2 b")


@pytest.mark.parametrize(
    "word, start",
    [("90", 90), ("90m", 90), ("2h", 120), ("1h30m", 90),
     ("99999", 99999), ("1666h39m", 99999)],
)
def test_forms_and_limit_of_the_time(word, start):
    assert_plan(f"a 1 after={word}", f"{start} {start + 1} a")


@pytest.mark.parametrize(
    "word",
    ["after=", "after=-1", "after=100000", "after=1667h", "after=1h60m",
     "after=1.5h", "after=x", "after==1"],
)
def test_bad_time(word):
    assert_fault(run_command(f"a 1 {word}", ["plan"]), 1,
                 f"line 1: bad setting {word}".encode())


def test_repeated_setting():
    assert_fault(run_command("a 1 after=1 after=1", ["plan"]), 1,
                 b"line 1: repeated setting after=1")


def test_summary_counts_the_waiting_as_idle():
    assert_output(
        run_command("a 5 after=10", ["summary"]),
        ["jobs 1", "end 15", "work 5", "worker 1 busy 5 idle 10", "late 0"],
    )
