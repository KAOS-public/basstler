import pytest

from test_faults import assert_argument_fault, assert_fault
from test_plan import assert_output, assert_plan, run


@pytest.mark.parametrize(
    "text, expected",
    [
        ("@worker Anna\na 1\n", "0 1 a Anna\n"),
        # The lines give the order of the workers, wherever they stand.
        ("a 3\n@worker Zoe\nb 1\nc 1\n@worker Bob\n",
         "0 3 a Zoe\n0 1 b Bob\n1 2 c Bob\n"),
        # The free worker standing first gets the job.
        ("@worker B\n@worker A\nx 1\ny 2\nz 1 x y\n",
         "0 2 y B\n0 1 x A\n2 3 z B\n"),
        # A worker and a job may share a name.
        ("@worker a\na 1\n", "0 1 a a\n"),
        ("  @worker  Anna # first\na 1\n", "0 1 a Anna\n"),
        ("@worker Anna\n", ""),
        # A directive in a comment is none.
        ("# @worker Anna\na 1 #@nope\n", "0 1 a\n"),
    ],
)
def test_plan(text, expected):
    assert_plan(text, expected)


def test_more_workers_than_can_be_numbered():
    workers = "".join(f"@worker w{i}\n" for i in range(100))
    jobs = "".join(f"j{i} 1\n" for i in range(100))

    result = run(workers + jobs, "plan")

    assert result.stdout.splitlines()[-1] == "0 1 j99 w99"


def test_late_and_clock():
    assert_plan("@worker Anna\na 2 due=1\n", "08:00 08:02 a Anna late 1\n",
                "--clock", "08:00")


def test_summary():
    assert_output(
        "@worker Anna\n@worker bob\na 60\n",
        "jobs 1\nend 60\nwork 60\nworker Anna busy 60 idle 0\n"
        "worker bob busy 0 idle 60\nlate 0\n",
        "summary")


@pytest.mark.parametrize(
    "text, fault",
    [
        ("@", "line 1: unknown directive @"),
        ("@Worker a", "line 1: unknown directive @Worker"),
        ("@workers a", "line 1: unknown directive @workers"),
        ("@job! b! c", "line 1: unknown directive @job!"),
        ("@worker", "line 1: no name"),
        ("@worker # Anna", "line 1: no name"),
        ("@worker a! b", "line 1: bad name a!"),
        ("@worker \u212a", "line 1: bad name \u212a"),
        ("@worker abcdefghijklmnopqrstu",
         "line 1: bad name abcdefghijklmnopqrstu"),
        ("@worker Anna\n@worker ANNA x", "line 2: duplicate worker ANNA"),
        # A worker is no job.
        ("@worker Anna\na 1 Anna", "line 2: unknown job Anna"),
        ("a 1 @worker", "line 1: bad name @worker"),
        # The first faulty line, of either kind.
        ("a\n@worker", "line 1: no length"),
        ("@worker\na", "line 1: no name"),
        ("a 1 a\n@worker", "line 2: no name"),
    ],
)
def test_fault(text, fault):
    assert_fault(text, fault)


TWO_WORKERS = "@worker Anna\n@worker Bob\nbuild 30\nsweep 10\n"


@pytest.mark.parametrize(
    "text, count, expected",
    [
        (TWO_WORKERS, "1", "0 30 build Anna\n30 40 sweep Anna\n"),
        (TWO_WORKERS, "2", "0 30 build Anna\n0 10 sweep Bob\n"),
        # No numbered workers are added.
        (TWO_WORKERS, "3", "0 30 build Anna\n0 10 sweep Bob\n"),
        ("@worker Anna\na 1\nb 1\n", "99", "0 1 a Anna\n1 2 b Anna\n"),
        # The first introduced, wherever the lines stand.
        ("a 1\n@worker Zoe\nb 1\n@worker Bob\n", "1",
         "0 1 a Zoe\n1 2 b Zoe\n"),
        ("@worker Anna\n", "1", ""),
    ],
)
def test_plan_with_fewer_workers(text, count, expected):
    assert_plan(text, expected, "--workers", count)


def test_summary_leaves_out_missing_workers():
    assert_output(
        TWO_WORKERS,
        "jobs 2\nend 40\nwork 40\nworker Anna busy 40 idle 0\nlate 0\n",
        "summary", "--workers", "1")


def test_why_with_fewer_workers():
    assert_output(TWO_WORKERS, "start 30\nready 0\ndelay 30\n",
                  "why", "sweep", "--workers", "1")


@pytest.mark.parametrize(
    "command", [("plan",), ("summary",), ("critical",), ("why", "a")])
@pytest.mark.parametrize(
    "text, fault",
    [
        # The lines of missing workers are still checked.
        ("@worker A\n@worker B b!", "line 2: bad name b!"),
        ("@worker A\n@worker B\n@worker b", "line 3: duplicate worker b"),
        ("@worker A\n@worker", "line 2: no name"),
        # A missing worker is unknown.
        ("@worker A\n@worker B\na 1 on=B", "unknown worker B"),
        # Their skills are missing too.
        ("@worker A\n@worker B x\na 1 needs=x", "no worker can do a"),
        # An unknown worker comes before a job that none can do.
        ("@worker A\n@worker B x\na 1 needs=x\nb 1 on=B",
         "unknown worker B"),
    ],
)
def test_fault_with_worker_count(command, text, fault):
    assert_fault(text, fault, *command, "--workers", "1")


def test_argument_fault_comes_first():
    assert_argument_fault(
        "@worker Anna\n", ("plan", "--workers", "0"),
        "bad value for --workers")
