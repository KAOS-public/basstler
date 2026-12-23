"""Jobs that only one worker may do."""

import pytest

from test_faults import assert_fault
from test_plan import assert_plan, assert_prints, run

TWO = "@worker Anna\n@worker Bob\n"


def test_the_example_of_the_requirement():
    assert_plan(TWO + "sweep 10 on=bob\nbuild 5\n", "0 5 build Anna", "0 10 sweep Bob")


@pytest.mark.parametrize("number", ["1", "2", "3"])
def test_numbered_workers(number):
    assert_plan(f"a 1 on={number}\n", f"0 1 a {number}", options=("--workers", "3"))


def test_worker_1_is_there_without_any_workers():
    assert_plan("a 1 on=1\n", "0 1 a")


def test_a_worker_may_be_named_like_a_number():
    assert_plan("@worker x\n@worker 01\na 1 on=01\n", "0 1 a 01")


def test_jobs_for_one_worker_wait_while_others_go_on():
    assert_plan(
        TWO + "a 5 on=Anna\nb 5 on=ANNA prio=9\nc 1 prio=0\nd 1 on=anna prio=0\n",
        "0 5 b Anna",
        "0 1 c Bob",
        "5 10 a Anna",
        "10 11 d Anna",
    )


def test_a_free_worker_stays_idle_if_the_job_is_for_another():
    assert_plan(TWO + "a 2 on=Bob\nb 3 on=Bob\n", "0 3 b Bob", "3 5 a Bob")


def test_the_worker_also_needs_the_skills():
    assert_plan(
        "@worker a x\n@worker b x\nj 1 on=b needs=x\nk 1 needs=x\n",
        "0 1 k a",
        "0 1 j b",
    )


def test_pauses_and_dependencies():
    assert_plan(
        TWO + "@pause 3 2\na 2\nb 2 a on=Bob\n",
        "0 2 a Anna",
        "3 5 @pause",
        "5 7 b Bob",
    )


def test_why_and_summary():
    text = TWO + "a 4 on=Bob prio=9\nb 1 on=Bob\n"
    assert_prints(run(text, "why", "b"), ["start 4", "ready 0", "delay 4"])
    assert "worker Anna busy 0 idle 5\n" in run(text, "summary").stdout


@pytest.mark.parametrize("command", [["plan"], ["summary"], ["critical"], ["why", "z"]])
@pytest.mark.parametrize(
    "text, options, word",
    [
        ("a 1 on=2", [], "2"),
        ("a 1 on=02", ["--workers", "3"], "02"),
        ("a 1 on=0", ["--workers", "3"], "0"),
        ("a 1 on=4", ["--workers", "3"], "4"),
        (TWO + "a 1 on=1", [], "1"),
        (TWO + "a 1 on=Bob\nb 1 on=CarL\nc 1 on=Dan", [], "CarL"),
    ],
)
def test_unknown_worker(command, text, options, word):
    result = run(text, *command, *options)
    assert_fault(result, 1, f"unknown worker {word}")


@pytest.mark.parametrize(
    ("text", "options", "fault"),
    [
        (TWO + "a 1 on=Bob needs=x", ["--workers", "1"], "unknown worker Bob"),
        ("a 1 needs=x\nb 1 on=x", [], "unknown worker x"),
        ("a 1 a on=x", [], "unknown worker x"),
        ("a 1 on=x\nb", [], "line 2: no length"),
        ("a 1 on=1 needs=x", [], "no worker can do a"),
        ("@worker a\n@worker b x\nj 1 on=a needs=x", [], "no worker can do j"),
        ("a 1 a on=1 needs=x", [], "no worker can do a"),
    ],
)
def test_the_order_of_the_faults(text, options, fault):
    assert_fault(run(text, "plan", *options), 1, fault)


@pytest.mark.parametrize("value", ["", "a.b", "a,b", "a=b", "é", "a" * 21])
def test_faulty_value(value):
    result = run(f"j 1 on={value}\n", "plan")
    assert_fault(result, 1, f"line 1: bad setting on={value}")


def test_repeated_setting():
    result = run("j 1 on=1 on=1\n", "plan")
    assert_fault(result, 1, "line 1: repeated setting on=1")
