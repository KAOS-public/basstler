import pytest
from running import assert_fault, assert_output, assert_plan, run


def test_the_free_worker_standing_first_gets_the_job():
    assert_plan("@worker Zoe\n@worker Anna\na 5\nb 2\nc 3\n",
                "0 5 a Zoe", "0 3 c Anna", "3 5 b Anna")


def test_lines_may_stand_anywhere_and_give_the_order():
    assert_plan("a 1\n  @worker  B # first\nb 1\n@worker A\n",
                "0 1 a B", "0 1 b A")


def test_one_named_worker_is_shown():
    assert_plan("@worker Anna\na 1\n", "0 1 a Anna")


def test_name_comes_before_late_and_clock_applies():
    assert_output(run("@worker Anna\na 5 due=1\n", "plan", "--clock", "08:00"),
                  "08:00 08:05 a Anna late 4")


def test_summary():
    text = "@worker Anna\n@worker bo\nbuild 60\nsweep 20\n"
    assert_output(run(text, "summary"),
                  "jobs 2", "end 60", "work 80",
                  "worker Anna busy 60 idle 0", "worker bo busy 20 idle 40",
                  "late 0")


def test_summary_without_jobs():
    assert_output(run("@worker Anna\n", "summary"),
                  "jobs 0", "end 0", "work 0",
                  "worker Anna busy 0 idle 0", "late 0")


def test_more_than_99_workers():
    workers = "".join(f"@worker w{i}\n" for i in range(101))
    jobs = "".join(f"j{i} 1\n" for i in range(101))
    assert_plan(workers + jobs, *[f"0 1 j{i} w{i}" for i in range(101)])


def test_worker_and_job_may_share_a_name():
    assert_plan("@worker A\na 1\nb 1 A\n", "0 1 a A", "1 2 b A")


def test_a_worker_is_no_job():
    assert_fault(run("@worker w\na 1 w\n", "plan"), 1,
                 "line 2: unknown job w")


@pytest.mark.parametrize("line, fault", [
    ("@", "unknown directive @"),
    ("@Worker a", "unknown directive @Worker"),
    ("@workers a", "unknown directive @workers"),
    ("@workera", "unknown directive @workera"),
    ("@job 1", "unknown directive @job"),
    ("@worker", "no name"),
    ("@worker # Anna", "no name"),
    ("@worker a.b c", "bad name a.b"),
    ("@worker @worker", "bad name @worker"),
    ("@worker " + "a" * 21, "bad name " + "a" * 21),
    ("@worker a b.c", "bad name b.c"),
    ("@worker a b c! d?", "bad name c!"),
    ("@worker a prio=1", "bad name prio=1"),
    ("@worker a b,c", "bad name b,c"),
    ("@worker a " + "b" * 21, "bad name " + "b" * 21),
])
def test_faulty_worker_line(line, fault):
    result = run(f"{line}\n", "plan")
    assert_fault(result, 1, f"line 1: {fault}")


@pytest.mark.parametrize("line", ["@worker ANNA", "@worker ANNA more"])
def test_duplicate_worker(line):
    assert_fault(run(f"@worker Anna\n{line}\n", "plan"), 1,
                 "line 2: duplicate worker ANNA")


@pytest.mark.parametrize("text, message", [
    ("a\n@x\n", "line 1: no length"),
    ("@x\na\n", "line 1: unknown directive @x"),
])
def test_first_faulty_line_is_reported(text, message):
    assert_fault(run(text, "plan"), 1, message)


def test_argument_fault_goes_before_text_faults():
    result = run("@worker a\n", "plan", "--workers", "0")
    assert_fault(result, 2, "bad value for --workers")


def test_cycle_with_named_workers():
    assert_fault(run("@worker a\nb 1 b\n", "plan"), 1, "cycle b b")
