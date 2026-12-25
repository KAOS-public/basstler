import pytest

from running import assert_fault, assert_output, run_command


def assert_plan(text, *lines, arguments=()):
    assert_output(run_command(text, ["plan", *arguments]), lines)


def test_job_goes_to_the_named_worker_in_any_case():
    assert_plan(
        "@worker Anna\n@worker Bob\nsweep 10 on=bOB\nbuild 5",
        "0 5 build Anna", "0 10 sweep Bob",
    )


def test_jobs_with_equal_needs_but_different_workers_do_not_block():
    assert_plan(
        "@worker a\n@worker b\n"
        "x 5 on=a prio=9\ny 5 on=A prio=8\nz 2 on=b prio=0",
        "0 5 x a", "0 2 z b", "5 10 y a",
    )


def test_free_job_does_not_block_a_bound_one():
    assert_plan(
        "@worker a\n@worker b\nx 5 prio=9\ny 5 prio=8 on=a\nz 2 on=b",
        "0 5 x a", "0 2 z b", "5 10 y a",
    )


@pytest.mark.parametrize(
    "text, arguments, line",
    [
        ("j 1 on=2", ["--workers", "3"], "0 1 j 2"),
        ("j 1 on=1", ["--workers", "3"], "0 1 j 1"),
        ("j 1 on=1", [], "0 1 j"),
        ("@worker a s\nj 1 on=a needs=s", [], "0 1 j a"),
    ],
)
def test_worker_that_exists(text, arguments, line):
    assert_plan(text, line, arguments=arguments)


@pytest.mark.parametrize("command", ["plan", "summary", "critical"])
@pytest.mark.parametrize(
    "text, arguments, fault",
    [
        ("j 1 on=2", [], "unknown worker 2"),
        ("j 1 on=4", ["--workers", "3"], "unknown worker 4"),
        ("j 1 on=02", ["--workers", "3"], "unknown worker 02"),
        ("@worker a\nj 1 on=1", [], "unknown worker 1"),
        ("a 1 needs=x\nb 1 on=Zed\nc 1 on=y", [], "unknown worker Zed"),
        ("@worker a\n@worker b\nj 1 on=b", ["--workers", "1"],
         "unknown worker b"),
        ("@worker a\n@worker b s\nj 1 on=a needs=s", [], "no worker can do j"),
        ("j 1 on=1 needs=s", [], "no worker can do j"),
        ("j 1 on=b\nk", [], "line 2: no length"),
        ("j 1 on=", [], "line 1: bad setting on="),
        ("j 1 on=a,b", [], "line 1: bad setting on=a,b"),
        ("j 1 on=1 on=1", [], "line 1: repeated setting on=1"),
        ("j 1 On=1", [], "line 1: unknown setting On=1"),
    ],
)
def test_faults(command, text, arguments, fault):
    result = run_command(text, [command, *arguments])
    assert_fault(result, 1, fault.encode())
