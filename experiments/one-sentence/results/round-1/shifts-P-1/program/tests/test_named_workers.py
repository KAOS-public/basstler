"""Workers that the text names with @worker lines."""

import pytest

from test_faults import assert_fault
from test_plan import assert_plan, assert_prints, run


def test_names_stand_where_the_numbers_would_be():
    assert_plan(
        "@worker Zoe\n@worker Anna\na 3\nb 1\nc 1\n",
        "0 3 a Zoe",
        "0 1 b Anna",
        "1 2 c Anna",
    )


def test_one_named_worker_is_shown():
    assert_plan("@worker Anna\na 1\n", "0 1 a Anna")


def test_lines_may_stand_anywhere_and_give_the_order():
    assert_plan(
        "a 1\n  @worker B # first\nb 1\n@worker A\n",
        "0 1 a B",
        "0 1 b A",
    )


def test_a_worker_and_a_job_may_share_a_name():
    assert_plan("@worker a\na 1\nb 1 A\n", "0 1 a a", "1 2 b a")


def test_late_and_clock_with_names():
    assert_plan(
        "@worker Anna\na 2 due=1\n",
        "08:00 08:02 a Anna late 1",
        options=("--clock", "08:00"),
    )


def test_more_workers_than_can_be_asked_for_by_number():
    text = "".join(f"@worker w{i}\nj{i} 1\n" for i in range(120))
    assert_plan(text, *[f"0 1 j{i} w{i}" for i in range(120)])


def test_summary_names_every_worker():
    result = run("@worker Anna\n@worker bo\na 60\n", "summary")
    assert result.returncode == 0
    assert result.stderr == ""
    assert result.stdout == (
        "jobs 1\nend 60\nwork 60\n"
        "worker Anna busy 60 idle 0\n"
        "worker bo busy 0 idle 60\n"
        "late 0\n"
    )


def test_workers_without_jobs():
    assert_plan("@worker Anna\n")
    result = run("@worker Anna\n", "summary")
    assert "worker Anna busy 0 idle 0\n" in result.stdout


def test_the_example_of_fewer_workers():
    assert_plan(
        "@worker Anna\n@worker Bob\nbuild 30\nsweep 10\n",
        "0 30 build Anna",
        "30 40 sweep Anna",
        options=("--workers", "1"),
    )


@pytest.mark.parametrize("number", ["2", "3", "99"])
def test_as_many_or_more_workers_asked_for_than_named(number):
    assert_plan(
        "@worker Anna\n@worker Bob\na 1\nb 1\nc 1\n",
        "0 1 a Anna",
        "0 1 b Bob",
        "1 2 c Anna",
        options=("--workers", number),
    )


def test_the_first_introduced_are_there_wherever_their_lines_stand():
    assert_plan(
        "a 1\n@worker Zoe\nb 1\n@worker Bob\n@worker Anna\n",
        "0 1 a Zoe",
        "0 1 b Bob",
        options=("--workers", "2"),
    )


def test_the_others_are_not_in_the_summary():
    result = run("@worker Anna\n@worker Bob\na 6\n", "summary", "--workers", "1")
    assert_prints(
        result,
        ["jobs 1", "end 6", "work 6", "worker Anna busy 6 idle 0", "late 0"],
    )


def test_why_is_explained_without_the_others():
    text = "@worker Anna\n@worker Bob\na 4\nb 1\n"
    result = run(text, "why", "b", "--workers", "1")
    assert_prints(result, ["start 4", "ready 0", "delay 4"])


@pytest.mark.parametrize("command", [["plan"], ["summary"], ["critical"], ["why", "z"]])
@pytest.mark.parametrize(
    "jobs, fault",
    [
        ("a 1 on=bOb", "unknown worker bOb"),
        ("a 1 needs=weld", "no worker can do a"),
    ],
)
def test_jobs_that_only_the_others_could_do(command, jobs, fault):
    text = f"@worker Anna\n@worker Bob weld\n{jobs}\n"
    assert_fault(run(text, *command, "--workers", "1"), 1, fault)


@pytest.mark.parametrize(
    "line, fault",
    [
        ("@worker b.c", "bad name b.c"),
        ("@worker b c!", "bad name c!"),
        ("@worker A", "duplicate worker A"),
        ("@worker", "no name"),
    ],
)
def test_the_lines_of_the_others_are_still_checked(line, fault):
    result = run(f"@worker a\n{line}\n", "plan", "--workers", "1")
    assert_fault(result, 1, f"line 2: {fault}")


def test_cycles_are_found_with_named_workers():
    assert_fault(run("@worker a\nb 1 b\n", "plan"), 1, "cycle b b")
