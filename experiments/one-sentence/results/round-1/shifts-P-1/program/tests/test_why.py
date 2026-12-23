"""The explanation that the command why prints."""

import pytest

from test_faults import assert_fault
from test_plan import assert_prints, run


def assert_why(text, arguments, *lines):
    assert_prints(run(text, "why", *arguments), lines)


def test_the_example_of_the_requirement():
    assert_why(
        "build 30 prio=7\nwire 20 prio=6\nblock 30\npaint 5 build wire after=60\n",
        ["paint"],
        "start 80",
        "build ends 30",
        "wire ends 50",
        "after 60",
        "ready 60",
        "delay 20",
    )


def test_a_job_that_waits_for_nothing():
    assert_why("a 5\nb 1\n", ["b"], "start 5", "ready 0", "delay 5")


@pytest.mark.parametrize("after", [0, 7])
def test_a_set_after_time_is_shown(after):
    assert_why(
        f"a 1 after={after}\n",
        ["a"],
        f"start {after}",
        f"after {after}",
        f"ready {after}",
        "delay 0",
    )


def test_dependencies_in_the_order_of_the_line_each_once_as_spelled():
    assert_why(
        "z 1 Bee a bee A\nA 2\nBee 3\n",
        ["Z"],
        "start 5",
        "Bee ends 3",
        "A ends 5",
        "ready 5",
        "delay 0",
    )


def test_clock_changes_points_but_not_the_delay():
    assert_why(
        "x 100\na 1\nb 1 a after=50\n",
        ["--clock", "23:00", "b"],
        "start 00:41+1",
        "a ends 00:41+1",
        "after 23:50",
        "ready 00:41+1",
        "delay 0",
    )
    assert_why(
        "x 90\na 1\n",
        ["a", "--clock", "08:00"],
        "start 09:30",
        "ready 08:00",
        "delay 90",
    )


@pytest.mark.parametrize(
    "text, options",
    [
        ("a 9\nb 1\n", ["--workers", "2"]),
        ("@worker x\n@worker y\na 9\nb 1\n", []),
    ],
)
def test_workers_change_the_start(text, options):
    assert_why(text, [*options, "b"], "start 0", "ready 0", "delay 0")


def test_pauses_delay_the_start():
    assert_why("@pause 0 10\na 1\n", ["a"], "start 10", "ready 0", "delay 10")


@pytest.mark.parametrize(
    "arguments, fault",
    [
        ([], "no job given"),
        (["--workers", "2"], "no job given"),
        (["--clock"], "missing value for --clock"),
        (["--workers", "a"], "bad value for --workers"),
        (["--bad"], "unknown option --bad"),
        (["a", "b"], "unexpected argument b"),
        (["a", "a", "--bad"], "unexpected argument a"),
        (["--clock", "08:00", "a", "b"], "unexpected argument b"),
    ],
)
def test_faulty_arguments(arguments, fault):
    assert_fault(run("? ?\n", "why", *arguments), 2, fault)


@pytest.mark.parametrize("word", ["b", "a.b", "-a", "", "two words"])
def test_unknown_job(word):
    assert_fault(run("a 1\n", "why", word), 2, f"unknown job {word}")


def test_a_worker_is_no_job():
    assert_fault(run("@worker x\na 1\n", "why", "x"), 2, "unknown job x")


@pytest.mark.parametrize(
    "text, options, fault",
    [
        ("a", [], "line 1: no length"),
        ("@worker x\n@worker y\na 1 on=y", ["--workers", "1"], "unknown worker y"),
        ("a 1 needs=weld", [], "no worker can do a"),
        ("a 1 a", [], "cycle a a"),
    ],
)
def test_faults_of_the_text_go_before_the_unknown_job(text, options, fault):
    assert_fault(run(text, "why", "nothing", *options), 1, fault)
