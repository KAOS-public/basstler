import pytest

from test_faults import assert_fault
from test_plan import assert_plan, run


def assert_workers_plan(workers, text, *lines):
    assert_plan(text, *lines, options=("--workers", workers))


@pytest.mark.parametrize("workers", ["1", "01"])
def test_one_worker_asked_for_is_named(workers):
    assert_workers_plan(
        workers, "paint 20 build\nbuild 30\n", "0 30 build 1", "30 50 paint 1"
    )


def test_jobs_go_to_the_lowest_free_worker_in_text_order():
    assert_workers_plan("2", "a 3\nb 1\nc 1\n", "0 3 a 1", "0 1 b 2", "1 2 c 2")


@pytest.mark.parametrize("workers", ["3", "99"])
def test_workers_without_a_job_stay_idle(workers):
    assert_workers_plan(workers, "a 1\nb 1 a\n", "0 1 a 1", "1 2 b 1")


def test_all_jobs_ending_at_a_minute_are_finished_before_any_starts():
    # b ends on worker 2 together with a on worker 1; the first line, which
    # waits for b, goes before the free job and to worker 1.
    assert_workers_plan(
        "2",
        "late 1 b\na 2 prio=6\nb 2\nfree 1\n",
        "0 2 a 1",
        "0 2 b 2",
        "2 3 late 1",
        "2 3 free 2",
    )


def test_jobs_starting_together_are_printed_in_worker_order():
    assert_workers_plan(
        "3",
        "x 3\ny 1\nz 2\np 1 z\nq 1 y\n",
        "0 3 x 1",
        "0 2 z 2",
        "0 1 y 3",
        "1 2 q 3",
        "2 3 p 2",
    )


def test_the_most_workers():
    text = "".join(f"j{i} 1\n" for i in range(100))
    lines = [f"0 1 j{i} {i + 1}" for i in range(99)]
    assert_workers_plan("99", text, *lines, "1 2 j99 1")


def test_no_jobs_with_workers():
    assert_workers_plan("4", "")


@pytest.mark.parametrize(
    "arguments, fault",
    [
        (["--workers", "2"], "unknown command --workers"),
        (["plan", "--other"], "unknown option --other"),
        (["plan", "--"], "unknown option --"),
        (["plan", "--Workers", "2"], "unknown option --Workers"),
        (["plan", "--workers=2"], "unknown option --workers=2"),
        (["plan", "-workers"], "unexpected argument -workers"),
        (["plan", "--workers", "2", "3"], "unexpected argument 3"),
        (["plan", "x", "--other"], "unexpected argument x"),
        (["plan", "--other", "x"], "unknown option --other"),
        (["plan", "--workers", "2", "--workers"], "repeated option --workers"),
        (["plan", "--workers", "2", "--workers", "0"], "repeated option --workers"),
        (["plan", "--workers"], "missing value for --workers"),
        (["plan", "--workers", "--workers"], "bad value for --workers"),
        (["plan", "--workers", "--other"], "bad value for --workers"),
        (["plan", "--workers", "0", "--workers"], "bad value for --workers"),
        (["plan", "--workers", "x", "--other"], "bad value for --workers"),
    ],
)
def test_faulty_options(arguments, fault):
    assert_fault(run("? ?\n", *arguments), 2, fault)


@pytest.mark.parametrize(
    "value", ["", "0", "00", "100", "001", "-1", "+1", "1.0", " 1", "1\n", "١", "x"]
)
def test_bad_numbers_of_workers(value):
    result = run("a 1\n", "plan", "--workers", value)
    assert_fault(result, 2, "bad value for --workers")


def test_faulty_text_is_still_reported_with_workers():
    assert_fault(run("a 1 a\n", "plan", "--workers", "2"), 1, "cycle a a")
