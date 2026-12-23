import pytest

from test_plan import outcome


@pytest.mark.parametrize("text, arguments, expected", [
    ("@worker Anna\n@worker Bob\nsweep 10 on=bob\nbuild 5\n", [],
     "0 5 build Anna\n0 10 sweep Bob\n"),
    # A job waits for its worker, though another one is free.
    ("@worker a\n@worker b\nj 5 on=B\nk 5 on=b\n", [],
     "0 5 j b\n5 10 k b\n"),
    ("j 1 on=2\n", ["--workers", "3"], "0 1 j 2\n"),
    ("j 1 on=1\n", [], "0 1 j\n"),
    # Both the worker and the skills count, and jobs with the same skills
    # but other workers do not hold each other up.
    ("@worker a x\n@worker b x\nj 5 on=a needs=x\nk 5 on=a needs=x\n"
     "l 5 on=b needs=x\n", [],
     "0 5 j a\n0 5 l b\n5 10 k a\n"),
    # Priority decides the turn between a job on a worker and one for anyone.
    ("@worker a\nj 1\nk 1 on=a prio=9\n", [], "0 1 k a\n1 2 j a\n"),
])
def test_plan_with_jobs_for_one_worker(text, arguments, expected):
    assert outcome(text, "plan", *arguments) == (0, expected, "")


@pytest.mark.parametrize("command", ["plan", "summary", "critical"])
@pytest.mark.parametrize("text, arguments, fault", [
    # The first such job in the text, with the word as written.
    ("j 1 on=1\nk 1 on=Zed\nl 1 on=amy\n", [], "unknown worker Zed"),
    ("j 1 on=2\n", [], "unknown worker 2"),
    ("j 1 on=02\n", ["--workers", "3"], "unknown worker 02"),
    ("@worker a\nj 1 on=1\n", [], "unknown worker 1"),
    # A missing worker is unknown, with the word as written.
    ("@worker a\n@worker b\nj 1 on=B\n", ["--workers", "1"],
     "unknown worker B"),
    # It goes before a job nobody can do, and before a cycle.
    ("j 1 needs=x\nk 1 k on=b\n", [], "unknown worker b"),
    # Only the named worker may do the job, and only with the skills.
    ("@worker a\n@worker b x\nj 1 on=a needs=x\n", [], "no worker can do j"),
    ("j 1 on=1 needs=x\n", [], "no worker can do j"),
    ("j 1 on=b\nk x\n", [], "line 2: bad length x"),
])
def test_faults_of_the_whole_text(command, text, arguments, fault):
    assert outcome(text, command, *arguments) == (1, "", f"error: {fault}\n")


@pytest.mark.parametrize("text, fault", [
    ("j 1 on=\n", "bad setting on="),
    ("j 1 on=a!\n", "bad setting on=a!"),
    ("j 1 on=a,b\n", "bad setting on=a,b"),
    ("j 1 on=123456789012345678901\n", "bad setting on=123456789012345678901"),
    ("j 1 on=a on=a\n", "repeated setting on=a"),
    ("j 1 On=a\n", "unknown setting On=a"),
])
def test_faulty_setting(text, fault):
    assert outcome(text, "plan") == (1, "", f"error: line 1: {fault}\n")
