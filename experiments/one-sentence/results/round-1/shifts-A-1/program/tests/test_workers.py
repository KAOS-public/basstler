import pytest

from test_plan import outcome


@pytest.mark.parametrize("text, expected", [
    ("@worker Anna\nbuild 60\n", "0 60 build Anna\n"),
    # The order of the lines counts, wherever they stand, not the alphabet.
    ("a 2\n@worker Zoe\nb 1\n@worker Anna # second\nc 1\n",
     "0 2 a Zoe\n0 1 b Anna\n1 2 c Anna\n"),
    # The free worker standing first gets the job.
    ("@worker x\n@worker y\na 1\nb 2\nc 1 a b\n",
     "0 2 b x\n0 1 a y\n2 3 c x\n"),
    # A worker and a job may share a name.
    ("@worker build\nbuild 5\n", "0 5 build build\n"),
    ("@worker Anna\n", ""),
    ("  @worker   12345678901234567890#x\na 1\n",
     "0 1 a 12345678901234567890\n"),
    ("@worker A\na 5 due=4\n", "0 5 a A late 1\n"),
])
def test_plan_with_named_workers(text, expected):
    assert outcome(text, "plan") == (0, expected, "")


def test_more_than_99_named_workers():
    text = "".join(f"@worker w{i}\nj{i} 1\n" for i in range(101))
    code, output, errors = outcome(text, "plan")
    assert (code, errors) == (0, "")
    assert output.endswith("0 1 j100 w100\n")


def test_summary_with_named_workers():
    assert outcome("a 60\n@worker Anna\n@worker bob\n", "summary") == (
        0, "jobs 1\nend 60\nwork 60\nworker Anna busy 60 idle 0\n"
           "worker bob busy 0 idle 60\nlate 0\n", "")


@pytest.mark.parametrize("text, fault", [
    ("@\n", "line 1: unknown directive @"),
    ("@Worker a\n", "line 1: unknown directive @Worker"),
    ("@workers a\n", "line 1: unknown directive @workers"),
    ("@job! b! c\n", "line 1: unknown directive @job!"),
    ("@worker\n", "line 1: no name"),
    ("@worker # Anna\n", "line 1: no name"),
    ("@worker a! b\n", "line 1: bad name a!"),
    ("@worker @worker\n", "line 1: bad name @worker"),
    ("@worker Anna\n@worker ANNA x\n", "line 2: duplicate worker ANNA"),
    ("@worker a b! c\n", "line 1: bad name b!"),
    # The first faulty line, whatever its kind.
    ("a x\n@worker\n", "line 1: bad length x"),
    ("@worker\na x\n", "line 1: no name"),
    # A worker is no job.
    ("@worker Anna\na 1 Anna\n", "line 2: unknown job Anna"),
    ("a 1 @worker\n@worker b\n", "line 1: bad name @worker"),
])
def test_faulty_worker_lines(text, fault):
    assert outcome(text, "plan") == (1, "", f"error: {fault}\n")


TWO_WORKERS = "@worker Anna\n@worker Bob\nbuild 30\nsweep 10\n"


@pytest.mark.parametrize("text, count, expected", [
    (TWO_WORKERS, "1", "0 30 build Anna\n30 40 sweep Anna\n"),
    # As many as there are, or more: all are there, and none are added.
    (TWO_WORKERS, "2", "0 30 build Anna\n0 10 sweep Bob\n"),
    (TWO_WORKERS + "paint 5\n", "3",
     "0 30 build Anna\n0 10 sweep Bob\n10 15 paint Bob\n"),
    # The first by the order in the text, wherever the lines stand.
    ("a 2\n@worker Zoe\nb 1\n@worker Anna\n@worker Bob\n", "2",
     "0 2 a Zoe\n0 1 b Anna\n"),
])
def test_fewer_of_the_named_workers(text, count, expected):
    assert outcome(text, "plan", "--workers", count) == (0, expected, "")


def test_summary_leaves_out_missing_workers():
    assert outcome(TWO_WORKERS, "summary", "--workers", "1") == (
        0, "jobs 2\nend 40\nwork 40\nworker Anna busy 40 idle 0\nlate 0\n", "")


def test_why_with_a_missing_worker():
    assert outcome(TWO_WORKERS, "why", "sweep", "--workers", "1") == (
        0, "start 30\nready 0\ndelay 30\n", "")


@pytest.mark.parametrize("command", ["plan", "summary", "critical"])
@pytest.mark.parametrize("text, fault", [
    # The lines of missing workers are still checked.
    ("@worker a\n@worker b c!\n", "line 2: bad name c!"),
    ("@worker a\n@worker b\n@worker B\n", "line 3: duplicate worker B"),
    ("@worker a\n@worker b\nj 1 on=b\n", "unknown worker b"),
])
def test_faults_with_missing_workers(command, text, fault):
    assert outcome(text, command, "--workers", "1") == (
        1, "", f"error: {fault}\n")


def test_cycle_with_named_workers():
    assert outcome("@worker a\nb 1 b\n", "plan") == (1, "", "error: cycle b b\n")
